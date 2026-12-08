"""工作流：新建需求、记录确认、检查门禁、汇总状态。

核心不变式：
1. 进入某阶段前，之前每个阶段的产物必须存在；
2. 之前每个阶段必须有确认，且确认时记下的摘要要和当前产物一致；
3. 产物改一个字节，之前的确认就失效——必须重新确认。
"""

import re

from . import plan, stages, store

PROJECT_NAME = re.compile(r'^[a-z0-9][a-z0-9-]{0,40}$')

PRD_TEMPLATE = """# 需求：{project}

## 背景

<!-- 为什么做、谁在用、不做会怎样 -->

## 验收标准

- AC-1：
- AC-2：

## 非目标

- 
"""


def checkName(project):
    """项目名限定小写字母/数字/连字符，因为它会变成目录名。"""
    if not isinstance(project, str) or not PROJECT_NAME.match(project):
        raise ValueError('项目名只能由 1-41 位小写字母、数字或连字符组成')
    return project


def projectDir(project):
    return f'.cairn/projects/{checkName(project)}'


def statePath(project):
    return f'{projectDir(project)}/state.json'


def approvalPath(project):
    return f'{projectDir(project)}/approvals.json'


def artifactPath(project, stage, relative):
    return f'{projectDir(project)}/{relative}'


def initialize(root):
    """初始化工作区配置；重复执行不会覆盖已有内容。"""
    configPath = '.cairn/config.json'
    if store.readJson(root, configPath) is not None:
        return {'ok': True, 'created': False, 'config': configPath}
    store.writeJson(root, configPath, {'schema': 1, 'checks': [], 'created_at': store.nowIso()})
    return {'ok': True, 'created': True, 'config': configPath}


def create(root, project, level='L2'):
    """新建需求工作区，并放一份空的 PRD 模板。"""
    checkName(project)
    if store.readJson(root, statePath(project)) is not None:
        return {'ok': False, 'reasons': [f'项目已存在：{project}']}
    store.writeJson(root, statePath(project), {
        'schema': 1,
        'project': project,
        'level': level,
        'stage': 'prd',
        'created_at': store.nowIso(),
    })
    prdPath = artifactPath(project, 'prd', stages.ARTIFACTS['prd'][0])
    if store.readText(root, prdPath) is None:
        store.writeText(root, prdPath, PRD_TEMPLATE.format(project=project))
    return {'ok': True, 'project': project, 'state': statePath(project), 'prd': prdPath}


def loadState(root, project):
    state = store.readJson(root, statePath(project))
    if state is None:
        raise ValueError(f'项目不存在：{project}（先执行 cairn new --project {project}）')
    return state


def loadApprovals(root, project):
    return store.readJson(root, approvalPath(project), {}) or {}


def artifactsDigest(root, project, stage):
    """某阶段全部产物的联合摘要；任一产物缺失返回 None。"""
    parts = []
    for relative in stages.ARTIFACTS[stage]:
        value = store.fileDigest(root, artifactPath(project, stage, relative))
        if value is None:
            return None
        parts.append(f'{relative}:{value}')
    return store.digest('\n'.join(parts))


def missingArtifacts(root, project, stage):
    return [
        relative
        for relative in stages.ARTIFACTS[stage]
        if store.fileDigest(root, artifactPath(project, stage, relative)) is None
    ]


def gate(root, project, stage):
    """检查能否进入某阶段；返回未满足的原因，而不是只给一个布尔值。"""
    index = stages.index(stage)
    loadState(root, project)
    approvals = loadApprovals(root, project)
    reasons = []
    for earlier in stages.ORDER[:index]:
        missing = missingArtifacts(root, project, earlier)
        if missing:
            reasons.append(f'{earlier}：缺少产物 {", ".join(missing)}')
            continue
        record = approvals.get(earlier)
        if not record:
            reasons.append(f'{earlier}：尚未确认（cairn approve --stage {earlier}）')
            continue
        if record.get('digest') != artifactsDigest(root, project, earlier):
            reasons.append(f'{earlier}：产物在确认后已变更，需要重新确认')
    if stages.index(stage) > stages.ORDER.index('plan'):
        reasons.extend(planReasons(root, project))
    return {'ok': not reasons, 'project': project, 'stage': stage, 'reasons': reasons}


def planReasons(root, project):
    """任务图问题清单；文件不存在时返回空，缺失由阶段检查负责报告。"""
    spec = store.readJson(root, plan.planPath(project))
    if spec is None:
        return []
    return plan.validate(spec, plan.requirementIds(root, project))


def approve(root, project, stage, by='user'):
    """记录对某阶段产物的确认。摘要绑定当前内容，改了就失效。"""
    stages.index(stage)
    loadState(root, project)
    if stage == 'plan':
        problems = planReasons(root, project)
        if problems:
            return {'ok': False, 'project': project, 'stage': stage, 'reasons': problems}
    digest = artifactsDigest(root, project, stage)
    if digest is None:
        missing = missingArtifacts(root, project, stage)
        return {'ok': False, 'reasons': [f'{stage}：产物不存在 {", ".join(missing)}']}
    approvals = loadApprovals(root, project)
    approvals[stage] = {'at': store.nowIso(), 'by': by, 'digest': digest}
    store.writeJson(root, approvalPath(project), approvals)
    return {'ok': True, 'project': project, 'stage': stage, 'by': by, 'digest': digest}


def status(root, project):
    """逐阶段汇总：产物在不在、确认了没、确认是否已过期。"""
    state = loadState(root, project)
    approvals = loadApprovals(root, project)
    rows = []
    for stage in stages.ORDER:
        digest = artifactsDigest(root, project, stage)
        record = approvals.get(stage) or {}
        rows.append({
            'stage': stage,
            'label': stages.LABELS[stage],
            'artifacts': digest is not None,
            'approved': bool(record),
            'stale': bool(record) and record.get('digest') != digest,
            'approved_at': record.get('at'),
        })
    return {'ok': True, 'project': project, 'level': state.get('level'), 'stages': rows}


def context(root, project, stage):
    """门禁通过后，把到本阶段为止的产物一次性读出，作为给 AI 的上下文。"""
    outcome = gate(root, project, stage)
    if not outcome['ok']:
        return {'ok': False, 'project': project, 'stage': stage, 'reasons': outcome['reasons']}
    documents = {}
    for earlier in stages.ORDER[:stages.index(stage) + 1]:
        for relative in stages.ARTIFACTS[earlier]:
            documents[f'{earlier}/{relative}'] = store.readText(root, artifactPath(project, earlier, relative))
    return {'ok': True, 'project': project, 'stage': stage, 'documents': documents}
