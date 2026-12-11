"""阶段定义。顺序即门禁顺序；产物路径统一从 catalog 派生，避免两处各写一份。"""

from . import catalog

STAGES = tuple((name, label, catalog.stageArtifacts(name)) for name, label, _ in catalog.STAGES)

ORDER = tuple(stage for stage, _, _ in STAGES)
LABELS = {stage: label for stage, label, _ in STAGES}
ARTIFACTS = {stage: files for stage, _, files in STAGES}


def index(stage):
    """阶段序号；未知阶段直接报错，避免拼错名字静默通过。"""
    if stage not in ORDER:
        raise ValueError(f'未知阶段：{stage}（可选：{", ".join(ORDER)}）')
    return ORDER.index(stage)
