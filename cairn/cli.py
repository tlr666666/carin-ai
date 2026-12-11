"""命令行入口。所有命令输出 JSON；门禁未通过时退出码为 1，方便脚本和 AI 判断。"""

import argparse
import json

from . import __version__, contracts, execution, plan, stages, workflow


def planCheck(root, project):
    """校验任务图；返回问题清单与 Wave 分组。"""
    spec = plan.load(root, project)
    reasons = plan.validate(spec, plan.requirementIds(root, project))
    return {
        'ok': not reasons,
        'project': project,
        'plans': len(spec.get('plans') or []),
        'waves': plan.waves(spec),
        'reasons': reasons,
    }


def scopeCheck(root, project):
    """校验范围地图与 PRD 验收项是否对得上。"""
    reasons = contracts.validateScope(contracts.scopeMap(root, project), contracts.prdIds(root, project))
    return {'ok': not reasons, 'project': project, 'reasons': reasons}


def coverageCheck(root, project):
    """校验 coverage.json：验收项 → Plan → 文件 → 测试 → 断言。"""
    spec = plan.load(root, project)
    expected = contracts.requirements(root, project)
    reasons = contracts.checkCoverage(spec, contracts.coverageDoc(root, project), expected)
    return {'ok': not reasons, 'project': project, 'requirements': expected, 'reasons': reasons}


def viewReady(root, project, planId, limit):
    """只列出可领取的 Plan，不改任何状态。"""
    return execution.schedule(root, project, 'viewer', planId, limit, claim=False)


def dispatch(root, project, owner, planId, limit, ttl):
    """领取 Plan：写租约、记 token、尝试次数 +1。"""
    return execution.schedule(root, project, owner, planId, limit, ttl, claim=True)


def addRoot(parser):
    parser.add_argument('--root', default='.', help='工作区根目录，默认当前目录')


def buildParser():
    parser = argparse.ArgumentParser(
        prog='cairn',
        description='面向 AI 编码代理的阶段门禁运行时：产物落盘、人确认、下一阶段才放行。',
    )
    parser.add_argument('--version', action='version', version=f'cairn {__version__}')
    sub = parser.add_subparsers(dest='command', required=True)

    command = sub.add_parser('init', help='初始化工作区 .cairn/config.json')
    addRoot(command)
    command.set_defaults(handler=lambda args: workflow.initialize(args.root))

    command = sub.add_parser('new', help='新建需求工作区')
    command.add_argument('--project', required=True)
    command.add_argument('--level', default='L2', choices=('L1', 'L2', 'L3'))
    addRoot(command)
    command.set_defaults(handler=lambda args: workflow.create(args.root, args.project, args.level))

    command = sub.add_parser('approve', help='确认某阶段的产物')
    command.add_argument('--project', required=True)
    command.add_argument('--stage', required=True, choices=stages.ORDER)
    command.add_argument('--by', default='user')
    addRoot(command)
    command.set_defaults(handler=lambda args: workflow.approve(args.root, args.project, args.stage, args.by))

    command = sub.add_parser('gate', help='检查能否进入某阶段')
    command.add_argument('--project', required=True)
    command.add_argument('--stage', required=True, choices=stages.ORDER)
    addRoot(command)
    command.set_defaults(handler=lambda args: workflow.gate(args.root, args.project, args.stage))

    command = sub.add_parser('status', help='逐阶段查看产物与确认状态')
    command.add_argument('--project', required=True)
    addRoot(command)
    command.set_defaults(handler=lambda args: workflow.status(args.root, args.project))

    command = sub.add_parser('plan-check', help='校验任务图结构与依赖')
    command.add_argument('--project', required=True)
    addRoot(command)
    command.set_defaults(handler=lambda args: planCheck(args.root, args.project))

    command = sub.add_parser('context', help='门禁通过后读出上下文')
    command.add_argument('--project', required=True)
    command.add_argument('--stage', required=True, choices=stages.ORDER)
    addRoot(command)
    command.set_defaults(handler=lambda args: workflow.context(args.root, args.project, args.stage))

    command = sub.add_parser('scope-check', help='校验范围地图与验收项')
    command.add_argument('--project', required=True)
    addRoot(command)
    command.set_defaults(handler=lambda args: scopeCheck(args.root, args.project))

    command = sub.add_parser('coverage', help='校验需求覆盖表')
    command.add_argument('--project', required=True)
    addRoot(command)
    command.set_defaults(handler=lambda args: coverageCheck(args.root, args.project))

    command = sub.add_parser('prepare', help='按任务图初始化执行状态')
    command.add_argument('--project', required=True)
    addRoot(command)
    command.set_defaults(handler=lambda args: execution.prepare(args.root, args.project))

    command = sub.add_parser('next', help='列出可领取的 Plan（不写状态）')
    command.add_argument('--project', required=True)
    command.add_argument('--plan')
    command.add_argument('--limit', type=int, default=1)
    addRoot(command)
    command.set_defaults(handler=lambda args: viewReady(args.root, args.project, args.plan, args.limit))

    command = sub.add_parser('dispatch', help='领取 Plan 并写入租约')
    command.add_argument('--project', required=True)
    command.add_argument('--owner', default='main')
    command.add_argument('--plan')
    command.add_argument('--limit', type=int, default=1)
    command.add_argument('--ttl', type=int, default=1800)
    addRoot(command)
    command.set_defaults(
        handler=lambda args: dispatch(args.root, args.project, args.owner, args.plan, args.limit, args.ttl)
    )

    return parser


def main(argv=None):
    args = buildParser().parse_args(argv)
    try:
        result = args.handler(args)
    except (ValueError, OSError) as error:
        print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
