"""执行状态：初始化、可领任务、原子领取。

三条不变式：
1. 只有依赖全部 done 的 Plan 才能领
2. 每个 Plan 最多 MAX_ATTEMPTS 次尝试，超出只能人工重置
3. 领取在文件锁内完成，token 只交给领到的人
"""

import secrets
import time

from . import catalog, plan as planModule, store

LOCK = '.cairn/runtime/scheduler.lock'
MAX_ATTEMPTS = 3
CLAIMABLE = ('pending', 'failed')


def statePath(project):
    return catalog.artifactPath(project, 'execution_state')


def load(root, project):
    """读执行状态；不存在时返回空骨架，不抛错（prepare 之前的状态就是空的）。"""
    state = store.readJson(root, statePath(project))
    if not isinstance(state, dict) or state.get('schema') != 1:
        return {'schema': 1, 'plans': {}, 'events': []}
    state.setdefault('plans', {})
    state.setdefault('events', [])
    return state


def save(root, project, state):
    store.writeJson(root, statePath(project), state)


def prepare(root, project):
    """按任务图补齐状态条目；已有条目原样保留，重复执行安全。"""
    spec = planModule.load(root, project)
    state = load(root, project)
    created = []
    for item in spec.get('plans') or []:
        pid = item.get('id')
        if isinstance(pid, str) and pid not in state['plans']:
            state['plans'][pid] = {
                'status': 'pending',
                'attempts': 0,
                'lease': None,
                'baseline': {},
                'receipt': None,
            }
            created.append(pid)
    save(root, project, state)
    return {'ok': True, 'project': project, 'created': created, 'plans': sorted(state['plans'])}


def isDone(state, pid):
    return (state['plans'].get(pid) or {}).get('status') == 'done'


def ready(spec, state):
    """当前可领取的 Plan：状态可领、次数未用尽、依赖全部完成。"""
    result = []
    for item in spec.get('plans') or []:
        pid = item.get('id')
        record = state['plans'].get(pid) or {}
        if record.get('status') not in CLAIMABLE:
            continue
        if int(record.get('attempts') or 0) >= MAX_ATTEMPTS:
            continue
        if not all(isDone(state, dep) for dep in item.get('deps') or []):
            continue
        result.append(pid)
    return result


def baseline(root, files):
    """领取时给分配文件拍快照，complete 时用来判断有没有越权改动。"""
    result = {}
    for relative in files or []:
        value = store.fileDigest(root, relative)
        if value is not None:
            result[relative] = value
    return result


def schedule(root, project, owner, planId=None, limit=1, ttl=1800, claim=False, now=None):
    """列出（claim=False）或领取（claim=True）可执行的 Plan。

    claim=True 时整段读改写都在文件锁里完成，保证两个人同时 dispatch 只有一个成功。
    """
    if not isinstance(limit, int) or not 1 <= limit <= 8:
        raise ValueError('limit 必须是 1-8 的整数')
    if not isinstance(ttl, int) or not 1 <= ttl <= 86400:
        raise ValueError('ttl 必须是 1-86400 的整数')
    spec = planModule.load(root, project)
    byId = {item.get('id'): item for item in spec.get('plans') or []}

    def work():
        state = load(root, project)
        candidates = ready(spec, state)
        if planId:
            candidates = [pid for pid in candidates if pid == planId]
        chosen = candidates[:limit]
        expires = int(now if now is not None else time.time()) + ttl
        assignments = []
        for pid in chosen:
            item = byId.get(pid) or {}
            record = state['plans'][pid]
            files = item.get('files') or []
            assignment = {
                'plan': pid,
                'wave': item.get('wave'),
                'files': files,
                'tests': item.get('tests') or [],
            }
            if claim:
                token = secrets.token_hex(16)
                record['status'] = 'running'
                record['attempts'] = int(record.get('attempts') or 0) + 1
                record['lease'] = {'token': token, 'owner': owner, 'expires_at': expires, 'files': files}
                record['baseline'] = baseline(root, files)
                state['events'].append({
                    'at': store.nowIso(),
                    'action': 'start',
                    'plan': pid,
                    'owner': owner,
                    'attempt': record['attempts'],
                })
                assignment['lease'] = {'token': token, 'owner': owner, 'expires_at': expires}
            assignments.append(assignment)
        if claim and chosen:
            save(root, project, state)
        return {
            'ok': True,
            'project': project,
            'claimed': bool(claim),
            'assignments': assignments,
            'candidates': candidates,
        }

    if claim:
        return store.withLock(root, LOCK, work)
    return work()
