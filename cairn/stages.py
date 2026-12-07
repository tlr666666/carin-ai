"""阶段定义。元组顺序就是门禁顺序：后面的阶段必须等前面的产物被确认。"""

# stage, 中文名, 该阶段产出的文件（相对于 .cairn/projects/<project>/）
STAGES = (
    ('prd',     '需求与验收标准', ('01-prd/prd.md',)),
    ('design',  '技术方案',       ('02-design/design.md',)),
    ('plan',    '任务拆解',       ('03-plan/plan.json',)),
    ('build',   '实现与测试',     ('04-build/report.md',)),
    ('verify',  '验证交付',       ('05-verify/evidence.json',)),
    ('review',  '代码审查',       ('06-review/review.json',)),
    ('archive', '归档',           ('07-archive/archive.md',)),
)

ORDER = tuple(stage for stage, _, _ in STAGES)
LABELS = {stage: label for stage, label, _ in STAGES}
ARTIFACTS = {stage: files for stage, _, files in STAGES}


def index(stage):
    """阶段序号；未知阶段直接报错，避免拼错名字静默通过。"""
    if stage not in ORDER:
        raise ValueError(f'未知阶段：{stage}（可选：{", ".join(ORDER)}）')
    return ORDER.index(stage)
