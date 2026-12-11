"""文件层：所有落盘都经过这里，保证原子写、路径不越界、指纹可复算。"""

import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path


def nowIso():
    """本地时区的 ISO 时间戳，精确到秒。"""
    return datetime.now().astimezone().isoformat(timespec='seconds')


def inside(root, relative):
    """把相对路径解析到工作区内；越界（../、绝对路径、符号链接跳出）直接报错。"""
    rootPath = Path(root).resolve()
    target = (rootPath / relative).resolve()
    if target != rootPath and rootPath not in target.parents:
        raise ValueError(f'路径越界：{relative}')
    return target


def readText(root, relative):
    """读取文本；文件不存在返回 None（区分「不存在」和「空文件」）。"""
    path = inside(root, relative)
    return path.read_text(encoding='utf-8') if path.exists() else None


def writeText(root, relative, value):
    """原子写：先写同目录临时文件再 rename，避免中断留下半个文件。"""
    path = inside(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=str(path.parent), prefix='.tmp-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8', newline='\n') as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def readJson(root, relative, fallback=None):
    """读 JSON；不存在或空文件返回 fallback。"""
    text = readText(root, relative)
    if text is None or not text.strip():
        return fallback
    return json.loads(text)


def writeJson(root, relative, value):
    """写 JSON：键排序、缩进 2、保留中文，便于 diff 和人工阅读。"""
    writeText(root, relative, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def digest(text):
    """字符串指纹。"""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def withLock(root, relative, operation):
    """用排他创建文件保护一个临界区；锁里记 PID 与时间，便于人工排查。

    注意：进程被强杀会留下锁文件；回收必须由人确认（见 recover 系列命令），
    不按超时自动抢锁，否则两个执行者会同时改同一个状态文件。
    """
    path = inside(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = path.open('x', encoding='utf-8')
    except FileExistsError as error:
        raise ValueError(f'另一个操作持有锁：{relative}（确认无执行者后可删除该文件）') from error
    try:
        stream.write(json.dumps({'pid': os.getpid(), 'at': nowIso()}, ensure_ascii=False))
        stream.flush()
        os.fsync(stream.fileno())
        return operation()
    finally:
        stream.close()
        path.unlink()


def fileDigest(root, relative):
    """文件内容指纹；不存在返回 None。"""
    path = inside(root, relative)
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()
