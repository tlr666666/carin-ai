"""产物注册表：所有落盘路径集中在这里，其他模块只按 key 取路径。

这样做的原因很简单：路径写散在各处时，改一个目录名要改五六个文件，
而且很容易出现「校验读的是 A 路径、确认算的是 B 路径」这种静默错误。
"""

ARTIFACTS = {
    'prd':              ('01-prd/prd.md',                    '需求与验收标准'),
    'context':          ('02-context/context.md',             '代码探索'),
    'design':           ('03-design/tech_design.md',          '技术方案'),
    'scope_map':        ('04-scope/scope_map.json',           '范围地图'),
    'questions':        ('shared/question_backlog.json',      '待确认问题'),
    'level':            ('shared/level.json',                 '需求等级'),
    'plan_spec':        ('05-tasks/plan.json',                '任务图'),
    'execution_state':  ('06-execution/state.json',           '执行状态'),
    'execution_report': ('06-execution/execution_report.md',  '实现报告'),
    'coverage':         ('shared/coverage.json',              '需求覆盖'),
    'evidence':         ('07-verification/evidence.json',     '验证证据'),
    'review':           ('07-verification/review.json',       '审查记录'),
    'archive':          ('08-archive/archive.md',             '归档摘要'),
    'approvals':        ('shared/approvals.json',             '确认记录'),
}

# 阶段顺序 = 门禁顺序；每个阶段声明它产出哪些产物（catalog 的 key）
STAGES = (
    ('prd',     '需求与验收标准', ('prd',)),
    ('design',  '技术方案',       ('design',)),
    ('plan',    '任务拆解',       ('plan_spec',)),
    ('build',   '实现与测试',     ('execution_report',)),
    ('verify',  '验证交付',       ('evidence',)),
    ('review',  '代码审查',       ('review',)),
    ('archive', '归档',           ('archive',)),
)


def artifactPath(project, key):
    """产物在工作区里的相对路径。"""
    if key not in ARTIFACTS:
        raise ValueError(f'未知产物：{key}（可选：{", ".join(sorted(ARTIFACTS))}）')
    return f'.cairn/projects/{project}/{ARTIFACTS[key][0]}'


def stageArtifacts(stage):
    """某阶段产物的相对路径元组，供 stages 派生使用。"""
    for name, _, keys in STAGES:
        if name == stage:
            return tuple(ARTIFACTS[key][0] for key in keys)
    raise ValueError(f'未知阶段：{stage}')


def stageKeys(stage):
    for name, _, keys in STAGES:
        if name == stage:
            return keys
    raise ValueError(f'未知阶段：{stage}')
