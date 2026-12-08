"""任务图：加载、校验、按 Wave 分组。

校验规则（对应路线图 D2）：
1. id 唯一，且形如 PLAN-01
2. wave 是正整数
3. deps 里的 id 必须存在
4. 依赖的 wave 必须严格更小 —— 这一条顺带保证不会成环
5. 同一个 wave 内，两个 Plan 不能声明同一个文件
6. requirements 非空，且必须是验收项的子集
7. 全部验收项都必须被某个 Plan 覆盖

另外保留一次显式环检测：wave 字段非法时规则 4 会被跳过，环仍然要能报出来。
"""

import re

from . import store

PLAN_ID = re.compile(r'PLAN-\d{2,}')

# 从 PRD 里抠出验收项编号，形如「- AC-1：」或「- [ ] AC-1:」
AC_LINE = re.compile(r'^\s*-\s*(?:\[[ xX]\]\s*)?(AC-\d+)\s*[:：]', re.MULTILINE)


def planPath(project):
    return f'.cairn/projects/{project}/05-tasks/plan.json'


def scopePath(project):
    return f'.cairn/projects/{project}/04-scope/scope_map.json'


def prdPath(project):
    return f'.cairn/projects/{project}/01-prd/prd.md'


def load(root, project):
    """读取任务图；不存在时报出可执行的修复动作。"""
    spec = store.readJson(root, planPath(project))
    if spec is None:
        raise ValueError(f'缺少任务图：{planPath(project)}（先写 05-tasks/plan.json）')
    return spec


def requirementIds(root, project):
    """验收项来源：优先 scope_map.json，没有就退回 PRD 里的 AC 行。"""
    scope = store.readJson(root, scopePath(project))
    if isinstance(scope, dict) and isinstance(scope.get('requirements'), list):
        ids = [
            item.get('id')
            for item in scope['requirements']
            if isinstance(item, dict) and isinstance(item.get('id'), str) and item['id'].strip()
        ]
        if ids:
            return ids
    text = store.readText(root, prdPath(project)) or ''
    return AC_LINE.findall(text)


def waves(spec):
    """按 wave 分组，键升序，值是该 wave 内的 Plan id 列表。"""
    grouped = {}
    for plan in spec.get('plans') or []:
        if not isinstance(plan, dict):
            continue
        wave = plan.get('wave')
        if type(wave) is not int:
            continue
        grouped.setdefault(wave, []).append(plan.get('id'))
    return {wave: grouped[wave] for wave in sorted(grouped)}


def validate(spec, requirements):
    """返回问题清单；空列表表示任务图合法。"""
    if not isinstance(spec, dict):
        return ['任务图必须是 JSON 对象']
    if type(spec.get('schema')) is not int or spec['schema'] != 1:
        return ['任务图必须包含 "schema": 1']

    plans = spec.get('plans')
    if not isinstance(plans, list) or not plans:
        return ['任务图必须包含非空的 plans 数组']

    reasons = []
    seen = {}
    for index, plan in enumerate(plans):
        label = f'plans[{index}]'
        if not isinstance(plan, dict):
            reasons.append(f'{label} 必须是对象')
            continue
        pid = plan.get('id')
        if not isinstance(pid, str) or not PLAN_ID.fullmatch(pid):
            reasons.append(f'{label} 的 id 非法：{pid!r}（应形如 PLAN-01）')
            continue
        if pid in seen:
            reasons.append(f'Plan id 重复：{pid}')
            continue
        seen[pid] = plan

        wave = plan.get('wave')
        if type(wave) is not int or wave < 1:
            reasons.append(f'{pid} 的 wave 必须是正整数，实际为 {wave!r}')

        files = plan.get('files')
        if not isinstance(files, list) or not files:
            reasons.append(f'{pid} 的 files 必须是非空数组')
        elif any(not isinstance(item, str) or not item.strip() for item in files):
            reasons.append(f'{pid} 的 files 里有空的或非字符串路径')

        reqs = plan.get('requirements')
        if not isinstance(reqs, list) or not reqs:
            reasons.append(f'{pid} 的 requirements 必须是非空数组')

        deps = plan.get('deps', [])
        if not isinstance(deps, list):
            reasons.append(f'{pid} 的 deps 必须是数组')

    # 规则 3、4：依赖存在且更早
    for pid, plan in seen.items():
        deps = plan.get('deps') or []
        wave = plan.get('wave')
        for dep in (deps if isinstance(deps, list) else []):
            if dep not in seen:
                reasons.append(f'{pid} 依赖了不存在的 {dep}')
                continue
            depWave = seen[dep].get('wave')
            if type(wave) is int and type(depWave) is int and depWave >= wave:
                reasons.append(
                    f'{pid}(wave {wave}) 依赖 {dep}(wave {depWave})，依赖必须位于更早的 wave'
                )

    # 规则 5：同一 wave 内文件不重叠
    owners = {}
    for pid, plan in seen.items():
        wave = plan.get('wave')
        for file in plan.get('files') or []:
            key = (wave, file)
            if key in owners and owners[key] != pid:
                reasons.append(f'wave {wave} 中 {file} 同时属于 {owners[key]} 和 {pid}')
            else:
                owners[key] = pid

    # 规则 6、7：需求子集与全覆盖
    wanted = list(dict.fromkeys(requirements or []))
    if wanted:
        declared = set()
        for pid, plan in seen.items():
            for requirement in plan.get('requirements') or []:
                if requirement not in wanted:
                    reasons.append(f'{pid} 引用了需求中不存在的 {requirement}')
                declared.add(requirement)
        missing = [item for item in wanted if item not in declared]
        if missing:
            reasons.append(f'以下验收项没有任何 Plan 覆盖：{", ".join(missing)}')

    reasons.extend(cycleReasons(seen))
    return reasons


def cycleReasons(seen):
    """显式环检测：wave 非法时规则 4 会被跳过，这里兜底。"""
    reasons = []
    colour = {}

    def walk(node, trail):
        colour[node] = 1
        for dep in seen[node].get('deps') or []:
            if dep not in seen:
                continue
            if colour.get(dep) == 1:
                reasons.append('依赖成环：' + ' -> '.join(trail + [dep]))
                return True
            if colour.get(dep) is None and walk(dep, trail + [dep]):
                return True
        colour[node] = 2
        return False

    for pid in seen:
        if colour.get(pid) is None:
            walk(pid, [pid])
        if reasons:
            break
    return reasons
