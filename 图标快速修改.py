"""图标快速修改 · 单文件版（Flask + 本地浏览器 + desktop.ini）"""
import ctypes, os, sys, io, time, string, base64, hashlib, tempfile, threading, subprocess, webbrowser
from flask import Flask, request, jsonify, Response
app = Flask(__name__)
app.json.ensure_ascii = False
K32, S32, U32 = ctypes.windll.kernel32, ctypes.windll.shell32, ctypes.windll.user32
INI, PORT = 'desktop.ini', 17633
FA_RD, FA_SYS_HID, SHCNE_ASSOCCHANGED, SHCNF_IDLIST = 0x01, 0x06, 0x08000000, 0x0000
def need_admin():
    try:
        if S32.IsUserAnAdmin():
            return
    except Exception:
        pass
    exe = sys.executable
    params = '' if getattr(sys, 'frozen', False) else f'"{os.path.abspath(sys.argv[0])}"'
    S32.ShellExecuteW(None, 'runas', exe, params, None, 1)
    sys.exit()
def notify_shell():
    try:
        S32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    except Exception:
        pass
def pick(kind, title):
    import tkinter as tk
    from tkinter import filedialog
    r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)
    if kind == 'folder':
        v = filedialog.askdirectory(parent=r, title=title)
    else:
        v = filedialog.askopenfilename(parent=r, title=title,filetypes=[('图标文件', '*.ico *.exe *.dll'), ('所有文件', '*.*')])
    r.destroy()
    return v or ''
def _decode(b):
    if b[:2] == b'\xff\xfe': return b[2:].decode('utf-16-le', 'ignore')
    if b[:2] == b'\xfe\xff': return b[2:].decode('utf-16-be', 'ignore')
    if b[:3] == b'\xef\xbb\xbf': return b[3:].decode('utf-8', 'ignore')
    try:
        return b.decode('utf-8')
    except UnicodeDecodeError:
        return b.decode('gbk', 'ignore')
_ini_cache = {}
INI_TTL = 1.5   # 秒：TTL 内不再 stat，写操作会主动清
def read_ini(folder):
    """解析 desktop.ini：TTL + mtime 双闸，常态零系统调用"""
    now = time.monotonic()
    hit = _ini_cache.get(folder)
    if hit and now - hit[2] < INI_TTL:
        return hit[1]
    p = os.path.join(folder, INI)
    try:
        st = os.stat(p)
    except OSError:
        _ini_cache[folder] = (None, None, now)
        return None
    stamp = (st.st_mtime_ns, st.st_size)
    if hit and hit[0] == stamp:
        _ini_cache[folder] = (stamp, hit[1], now)
        return hit[1]
    try:
        with open(p, 'rb') as f:
            text = _decode(f.read())
    except OSError:
        return None
    res = {'_raw': text, 'icon': None, 'idx': 0, 'display': None}
    sec = ''
    for line in text.splitlines():
        s = line.strip().lstrip('\ufeff')
        if not s:
            continue
        if s[0] == '[' and s[-1] == ']':
            sec = s.lower()
            continue
        if sec != '[.shellclassinfo]' or '=' not in s:
            continue
        k, v = s.split('=', 1)
        k, v = k.strip().lower(), v.strip()
        if k in ('iconresource', 'iconfile') and res['icon'] is None:
            if ',' in v:
                res['icon'] = v.rsplit(',', 1)[0].strip()
                try:
                    res['idx'] = int(v.rsplit(',', 1)[1])
                except ValueError:
                    res['idx'] = 0
            else:
                res['icon'] = v
        elif k == 'localizedresourcename':
            res['display'] = v
    if res['icon'] and not os.path.isabs(res['icon']):
        res['icon'] = os.path.abspath(os.path.join(folder, res['icon']))
    res['_stamp'] = str(st.st_mtime_ns)
    _ini_cache[folder] = (stamp, res, now)
    return res
def write_ini(folder, icon=None, idx=None, display=None):
    """None=保持不变，''=清除"""
    folder = os.path.abspath(folder)
    p = os.path.join(folder, INI)
    cur = read_ini(folder) or {'_raw': '', 'icon': None, 'idx': 0, 'display': None}
    fic = cur['icon'] if icon is None else icon
    fidx = cur['idx'] if idx is None else idx
    fdp = cur['display'] if display is None else display
    if not fic and not fdp:
        try:
            K32.SetFileAttributesW(p, 0)
            os.remove(p)
        except OSError:
            pass
        a = K32.GetFileAttributesW(folder)
        if a & FA_RD:
            K32.SetFileAttributesW(folder, a & ~FA_RD)
        _ini_cache.pop(folder, None)
        notify_shell()
        return True
    lines = ['[.ShellClassInfo]']
    if fic:
        lines.append(f'IconResource={fic},{fidx or 0}')
    if fdp:
        lines.append('LocalizedResourceName=' + fdp)
    extra, sec = [], ''
    for line in cur['_raw'].splitlines():
        s = line.strip().lstrip('\ufeff')
        if not s:
            continue
        if s[0] == '[' and s[-1] == ']':
            sec = s.lower()
            if sec != '[.shellclassinfo]':
                extra.append(s)
        elif sec and sec != '[.shellclassinfo]':
            extra.append(line.rstrip())
    if extra:
        lines += [''] + extra
    body = '\r\n'.join(lines) + '\r\n'
    try:
        K32.SetFileAttributesW(p, 0)
        os.remove(p)
    except OSError:
        pass
    try:
        with open(p, 'wb') as f:
            f.write(body.encode('utf-16'))
    except OSError:
        with open(p, 'wb') as f:
            f.write(body.encode('utf-8-sig'))
    K32.SetFileAttributesW(p, FA_SYS_HID)
    K32.SetFileAttributesW(folder, K32.GetFileAttributesW(folder) | FA_RD)
    _ini_cache.pop(folder, None)
    notify_shell()
    return True
_cache_dir = os.path.join(tempfile.gettempdir(), 'iconfix-icon-cache')
_mem, _lock, _gdi_lock = {}, threading.Lock(), threading.Lock()
def _stamp(p):
    """只用 mtime_ns：目录的 st_size 在 scandir 与 os.stat 之间不一致（0 vs 4096）"""
    try:
        return str(os.stat(p).st_mtime_ns)
    except OSError:
        return '0'
def _hicon_png(hicon, size):
    """HICON → PNG，白底 + 完整 GDI 回收"""
    import win32ui, win32gui
    from PIL import Image
    screen = win32gui.GetDC(0)
    hdc = mem = bmp = None
    try:
        hdc = win32ui.CreateDCFromHandle(screen)
        mem = hdc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(hdc, size, size)
        mem.SelectObject(bmp)
        mem.FillSolidRect((0, 0, size, size), 0xFFFFFF)
        win32gui.DrawIconEx(mem.GetHandleOutput(), 0, 0, hicon, size, size, 0, None, 3)
        img = Image.frombuffer('RGB', (size, size), bmp.GetBitmapBits(True), 'raw', 'BGRX', 0, 1)
        out = io.BytesIO()
        img.save(out, 'PNG')
        return out.getvalue()
    finally:
        for fn in (lambda: win32gui.DeleteObject(bmp.GetHandle()) if bmp else None,lambda: mem.DeleteDC() if mem else None,lambda: hdc.DeleteDC() if hdc else None,lambda: win32gui.ReleaseDC(0, screen)):
            try:
                fn()
            except Exception:
                pass
def shell_icon(path, size):
    """SHGetFileInfoW：拿系统对该路径的显示图标；小尺寸走原生 16px"""
    from ctypes import wintypes
    class SHFI(ctypes.Structure):
        _fields_ = [('hIcon', wintypes.HICON), ('iIcon', ctypes.c_int), ('attr', wintypes.DWORD),('name', wintypes.WCHAR * 260), ('type', wintypes.WCHAR * 80)]
    fi = SHFI()
    S32.SHGetFileInfoW(path, 0, ctypes.byref(fi), ctypes.sizeof(fi), 0x100 | (0x1 if size <= 20 else 0))
    if not fi.hIcon:
        return None
    try:
        return _hicon_png(fi.hIcon, size)
    finally:
        try:
            U32.DestroyIcon(fi.hIcon)
        except Exception:
            pass
def file_icon(path, size, idx=0):
    """从 exe/dll/ico 取图标：按 ini 索引 → 索引 0 → Shell 兜底"""
    import win32gui
    from PIL import Image
    if path.lower().endswith('.ico'):
        img = Image.open(path).convert('RGBA')
        img.thumbnail((size, size), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, 'PNG')
        return out.getvalue()
    for i in dict.fromkeys((idx, 0)):
        try:
            large, small = win32gui.ExtractIconEx(path, i)
        except Exception:
            break
        png = _hicon_png(large[0], size) if large else None
        for h in list(large) + list(small):
            try:
                win32gui.DestroyIcon(h)
            except Exception:
                pass
        if png:
            return png
    return shell_icon(path, size)
def icon_png(path, size=32, idx=0, extract=False, only_cache=False, stamp=None):
    """only_cache=True 时只查缓存、绝不提取，用于列表内联；stamp 可复用调用方已取到的 stat"""
    key = hashlib.sha1(f'{path}|{size}|{idx}|{extract}|{stamp or _stamp(path)}'.encode('utf-8', 'ignore')).hexdigest()
    with _lock:
        hit = _mem.get(key)
    if hit is not None:
        return hit
    fp = os.path.join(_cache_dir, key + '.png')
    try:
        with open(fp, 'rb') as f:
            data = f.read()
    except OSError:
        data = None
    if data is None:
        if only_cache:
            return None
        with _gdi_lock:
            try:
                data = file_icon(path, size, idx) if extract else shell_icon(path, size)
            except Exception as e:
                print(f'icon({path}): {e}')
                data = None
        if data:
            try:
                os.makedirs(_cache_dir, exist_ok=True)
                with open(fp, 'wb') as f:
                    f.write(data)
            except OSError:
                pass
    if data:
        with _lock:
            _mem[key] = data
    return data
def _inline_icon(path, size=16, idx=0, extract=False, stamp=None):
    b = icon_png(path, size, idx, extract, only_cache=True, stamp=stamp)
    return base64.b64encode(b).decode('ascii') if b else None
def drives_info():
    out = []
    for L in string.ascii_uppercase:
        dp = f'{L}:\\'
        if not os.path.isdir(dp):
            continue
        vol, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
        label = vol.value if K32.GetVolumeInformationW(dp, vol, 261, None, None, None, fs, 261) else ''
        free, total = ctypes.c_ulonglong(), ctypes.c_ulonglong()
        try:
            K32.GetDiskFreeSpaceExW(dp, ctypes.byref(free), ctypes.byref(total), None)
        except Exception:
            pass
        out.append({'path': dp, 'letter': f'{L}:', 'label': label,'type': K32.GetDriveTypeW(dp), 'total': total.value, 'free': free.value})
    return out
parent_of = lambda p: '' if os.path.dirname(p) in ('', p) else os.path.dirname(p)
@app.route('/')
def index():
    r = Response(HTML_PAGE, mimetype='text/html')
    r.headers['Cache-Control'] = 'no-store'
    return r
@app.route('/icon')
def icon_route():
    path = request.args.get('path', '')
    try:
        size = max(16, min(int(request.args.get('size', 32)), 256))
    except ValueError:
        size = 32
    if not path:
        return Response(status=404)
    data = None
    if os.path.isdir(path):
        ini = read_ini(path)
        if ini and ini['icon'] and os.path.isfile(ini['icon']):
            data = icon_png(ini['icon'], size, ini['idx'], True, stamp=ini.get('_stamp'))
        if not data:
            data = icon_png(path, size)
    else:
        data = icon_png(path, size)
    if not data and size != 32:
        data = icon_png(path, 32)
    if not data:
        return Response(status=404)
    r = Response(data, mimetype='image/png')
    r.headers['Cache-Control'] = 'public, max-age=86400'
    return r
@app.route('/api/drives')
def api_drives():
    return jsonify([d['path'] for d in drives_info()])

@app.route('/api/browse')
def api_browse():
    raw = request.args.get('path', '')
    info = drives_info()
    drives = [d['path'] for d in info]
    if not raw:
        items = [{'name': d['label'] or d['letter'], 'path': d['path'], 'is_dir': True, 'kind': 'drive','letter': d['letter'], 'label': d['label'], 'dtype': d['type'],'total': d['total'], 'free': d['free'], 'size': 0, 'ext': '', 'ver': 0,'d': _inline_icon(d['path'], 16)} for d in info]
        return jsonify(ok=True, path='', parent=None, items=items, drives=drives, skipped=0)
    path = os.path.abspath(raw)
    if not os.path.isdir(path):
        return jsonify(ok=False, msg='路径不存在', path=path, parent=parent_of(path), items=[], drives=drives)
    dirs, files, skipped = [], [], 0
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    isdir = e.is_dir()
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    skipped += 1
                    continue
                if isdir:
                    ini = read_ini(e.path)
                    dsc = str(st.st_mtime_ns)
                    inline = None
                    if ini and ini['icon'] and os.path.isfile(ini['icon']):
                        inline = _inline_icon(ini['icon'], 16, ini['idx'], True, ini.get('_stamp'))
                    if not inline:
                        inline = _inline_icon(e.path, 16, stamp=dsc)
                    dirs.append({'name': e.name, 'path': e.path, 'is_dir': True, 'kind': 'folder','display': ini['display'] if ini else None,'icon': ini['icon'] if ini else None,'has_ini': bool(ini), 'ver': int(st.st_mtime), 'ext': '', 'size': 0,'d': inline})
                else:
                    ext = os.path.splitext(e.name)[1][1:].lower()
                    files.append({'name': e.name, 'path': e.path, 'is_dir': False,'kind': 'exe' if ext in ('exe', 'dll', 'ico') else 'file','display': None, 'icon': None, 'has_ini': False,'ext': ext, 'size': st.st_size, 'ver': int(st.st_mtime),'d': _inline_icon(e.path, 16, stamp=str(st.st_mtime_ns))})
    except PermissionError:
        return jsonify(ok=False, msg='没有权限访问这个文件夹', path=path,parent=parent_of(path), items=[], drives=drives)
    dirs.sort(key=lambda x: x['name'].lower())
    files.sort(key=lambda x: x['name'].lower())
    return jsonify(ok=True, path=path, parent=parent_of(path), items=dirs + files,drives=drives, skipped=skipped)
@app.route('/api/set_icon', methods=['POST'])
def api_set_icon():
    d = request.get_json(silent=True) or {}
    folder, ic = d.get('folder', ''), (d.get('icon') or '').strip()
    if not folder or not os.path.isdir(folder):
        return jsonify(ok=False, msg='文件夹不存在')
    if ic and not os.path.isfile(ic):
        return jsonify(ok=False, msg='图标来源不存在')
    return jsonify(ok=write_ini(folder, icon=ic, idx=0))
@app.route('/api/set_display', methods=['POST'])
def api_set_display():
    d = request.get_json(silent=True) or {}
    folder = d.get('folder', '')
    if not folder or not os.path.isdir(folder):
        return jsonify(ok=False, msg='文件夹不存在')
    return jsonify(ok=write_ini(folder, display=(d.get('display') or '').strip()))
@app.route('/api/reset', methods=['POST'])
def api_reset():
    d = request.get_json(silent=True) or {}
    folder = d.get('folder', '')
    if not folder or not os.path.isdir(folder):
        return jsonify(ok=False, msg='文件夹不存在')
    return jsonify(ok=write_ini(folder, icon='', display=''))
@app.route('/api/pick_folder')
def api_pick_folder():
    return jsonify(path=pick('folder', '选择文件夹'))
@app.route('/api/pick_icon_file')
def api_pick_icon():
    return jsonify(path=pick('file', '选择图标文件（EXE / DLL / ICO）'))
@app.route('/api/open', methods=['POST'])
def api_open():
    p = (request.get_json(silent=True) or {}).get('path', '')
    if not p or not os.path.exists(p):
        return jsonify(ok=False)
    subprocess.Popen(['explorer', '/select,' + p] if os.path.isfile(p) else ['explorer', p])
    return jsonify(ok=True)
@app.route('/api/search_icons')
def api_search_icons():
    folder = request.args.get('folder', '')
    try:
        limit = min(int(request.args.get('limit', 200)), 500)
    except ValueError:
        limit = 200
    if not folder or not os.path.isdir(folder):
        return jsonify([])
    junk = ('api-ms-win-', 'ext-ms-', 'ucrtbase', 'vcruntime', 'msvcp', 'concrt', 'vccorlib')
    buckets = {'exe': [], 'ico': [], 'dll': []}
    seen = set()
    for n, (root, dirs, files) in enumerate(os.walk(folder)):
        if n > 500:
            break
        for f in sorted(files):
            low = f.lower()
            if low.startswith(junk) or low in seen:
                continue
            ext = os.path.splitext(low)[1]
            if ext not in ('.exe', '.dll', '.ico'):
                continue
            fp = os.path.join(root, f)
            if not os.path.isfile(fp):
                continue
            seen.add(low)
            buckets[ext[1:]].append({'name': f, 'abs': fp, 'rel': os.path.relpath(fp, folder)})
        if len(buckets['exe']) + len(buckets['ico']) >= limit:
            break
    return jsonify((buckets['exe'] + buckets['ico'] + buckets['dll'])[:limit])
_com = threading.local()
def _lnk_target(lnk):
    """每线程只 CoInitialize 一次并复用 WScript.Shell，124 条快捷方式从 124 次 Dispatch 降到 1 次"""
    import pythoncom
    from win32com.client import Dispatch
    sh = getattr(_com, 'sh', None)
    if sh is None:
        pythoncom.CoInitialize()
        sh = _com.sh = Dispatch('WScript.Shell')
    return sh.CreateShortcut(lnk).TargetPath or ''
def _ancestors(target):
    out, d = [], os.path.dirname(target)
    while d and len(out) < 24:
        out.append(d)
        par = os.path.dirname(d)
        if par == d:
            break
        d = par
    return out
@app.route('/api/shortcuts')
def api_shortcuts():
    up = os.environ.get('USERPROFILE', '')
    roots = [os.path.join(up, 'Desktop'), os.path.join(os.environ.get('PUBLIC', r'C:\Users\Public'), 'Desktop'),os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs'),r'C:\ProgramData\Microsoft\Windows\Start Menu\Programs']
    out, seen = [], set()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, dirnames, files in os.walk(root):
            if dirpath[len(root):].count(os.sep) >= 3:
                dirnames[:] = []
            for f in files:
                if not f.lower().endswith('.lnk'):
                    continue
                try:
                    t = _lnk_target(os.path.join(dirpath, f))
                except Exception:
                    continue
                if not t or t in seen or not os.path.isfile(t) or not t.lower().endswith(('.exe', '.dll', '.ico')):
                    continue
                seen.add(t)
                out.append({'lnk': os.path.join(dirpath, f), 'name': os.path.splitext(f)[0],'target': t, 'ancestors': _ancestors(t)})
                if len(out) >= 200:
                    return jsonify(out)
    return jsonify(out)

HTML_PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>图标快速修改</title>
<style>
*,*::before,*::after{box-sizing:border-box}:root{--bg:#FAFAFA;--sf:#FFF;--sub:#F7F7F7;--hv:#F4F4F4;--pr:#ECECEC;--sel:#E5F1FB;--ln:#E6E6E6;--ln2:#F0F0F0;--t1:#1A1A1A;--t2:#5C5C5C;--t3:#8A8A8A;--ac:#0067C0;--acp:#00518F;--acs:#E8F2FC;--mono:"Cascadia Mono",Consolas,"Microsoft YaHei UI",monospace}html,body{height:100%}body{margin:0;display:flex;flex-direction:column;height:100vh;overflow:hidden;background:var(--bg);font:13px/1.45 "Segoe UI Variable Text","Microsoft YaHei UI","Segoe UI",system-ui,sans-serif;color:var(--t1);-webkit-font-smoothing:antialiased}button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}input,select{font:inherit;color:inherit}
svg.i{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.4;stroke-linecap:round;stroke-linejoin:round;flex:none}:focus{outline:none}:focus-visible{outline:2px solid var(--ac);outline-offset:1px;border-radius:4px}.top{height:44px;flex:none;display:flex;align-items:center;gap:14px;padding:0 12px 0 14px;background:var(--sf);border-bottom:1px solid var(--ln)}.brand{display:flex;align-items:center;gap:7px;font-size:12.5px;font-weight:600;white-space:nowrap}.brand .mark{color:var(--ac)}
.crumbs{flex:1;display:flex;align-items:center;gap:1px;min-width:0;overflow:hidden;font-size:12px}.crumbs a{color:var(--t2);text-decoration:none;padding:3px 7px;border-radius:5px;white-space:nowrap}.crumbs a:hover{background:var(--hv);color:var(--t1)}.crumbs .cur{color:var(--t1);font-weight:600;padding:3px 7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.crumbs .sep{color:#C8C8C8;display:flex;margin:0 -1px}.tools{display:flex;align-items:center;gap:6px;flex:none}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:28px;padding:0 10px;border:1px solid var(--ln);border-radius:6px;background:var(--sf);font-size:12px;white-space:nowrap;transition:background 120ms}.btn:hover{background:var(--hv)}.btn:active{background:var(--pr)}.btn.primary{background:var(--ac);border-color:var(--ac);color:#FFF;font-weight:500}.btn.primary:hover{background:#0A6FCC}.btn.primary:active{background:var(--acp)}
.btn.ghost{border-color:transparent;color:var(--t2)}.btn.ghost:hover{background:var(--hv);color:var(--t1)}.btn[disabled]{opacity:.45;cursor:default}.btn[disabled]:hover{background:var(--sf)}.btn.w{width:100%}.iconbtn{width:28px;height:28px;display:inline-flex;align-items:center;justify-content:center;border-radius:6px;color:var(--t2)}
.iconbtn:hover{background:var(--hv);color:var(--t1)}.pathbar{height:24px;flex:none;display:flex;align-items:center;padding:0 14px;background:var(--sub);border-bottom:1px solid var(--ln2);font-family:var(--mono);font-size:11.5px;color:var(--t3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.main{flex:1;display:flex;min-height:0}.list{flex:1;display:flex;flex-direction:column;min-width:0;background:var(--sf)}.thead{flex:none;display:flex;align-items:center;height:26px;padding:0 16px;font-size:11px;color:var(--t3);border-bottom:1px solid var(--ln2)}.thead .c{flex:1}
.thead .ty{width:104px}.thead .sz{width:92px;text-align:right}.rows{flex:1;overflow:auto;outline:none}.row{display:flex;align-items:center;min-height:34px;padding:5px 14px;border-left:2px solid transparent;cursor:default;user-select:none}.row:hover{background:var(--hv)}.row.sel{background:var(--sel);border-left-color:var(--ac)}
.row .c{flex:1;display:flex;align-items:center;gap:9px;min-width:0}.row .ico{width:18px;display:flex;justify-content:center;flex:none}.row .ico img{width:16px;height:16px;display:block}img.dead{opacity:.16}.row .nm{min-width:0;display:flex;flex-direction:column;gap:1px}.row .n1{display:flex;align-items:center;gap:6px;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .n2{font-size:11px;color:var(--t3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.row .ty{width:104px;font-size:12px;color:var(--t2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.row .sz{width:92px;text-align:right;font-size:12px;color:var(--t2);font-variant-numeric:tabular-nums}.pill{flex:none;font-size:10.5px;line-height:15px;padding:0 5px;border-radius:4px;background:#EFEFEF;color:#5C5C5C}.empty{padding:56px 20px;text-align:center;color:var(--t3);font-size:12px;line-height:2}.panel{width:336px;flex:none;display:flex;flex-direction:column;overflow:auto;background:var(--bg);border-left:1px solid var(--ln)}
.ph{display:flex;align-items:flex-start;gap:12px;padding:16px}.ph img{width:44px;height:44px;flex:none;margin-top:1px}.ph .nm{font-size:14px;font-weight:600;line-height:1.35;word-break:break-all;display:flex;align-items:center;gap:6px;flex-wrap:wrap}.ph .mt{font-size:11px;color:var(--t3);margin-top:3px;word-break:break-all}.ph .mt.p{font-family:var(--mono)}.fields{margin:0;padding:12px 16px 14px;display:grid;grid-template-columns:58px 1fr;gap:7px 10px;background:var(--sf);border-top:1px solid var(--ln2);border-bottom:1px solid var(--ln2);font-size:12px}
.fields dt{color:var(--t3);font-size:11.5px;padding-top:1px}.fields dd{margin:0;word-break:break-all;line-height:1.5}.fields dd.m{font-family:var(--mono);font-size:11.5px;overflow-wrap:anywhere}.fields dd .dim{font-size:11px;color:var(--t3);margin-top:1px}.acts{padding:14px 16px 18px;display:flex;flex-direction:column;gap:8px;background:var(--sf);flex:1 0 auto}.acts.flat{background:transparent;padding-top:8px}
.cap{font-size:11px;color:var(--t3)}.hr{height:1px;background:var(--ln2);margin:4px 0}.pair{display:flex;gap:8px}.pair .btn{flex:1}.pair .btn.primary{flex:none;padding:0 14px}.acts input{height:28px;min-width:0;padding:0 9px;border:1px solid var(--ln);border-radius:6px;font-size:12px;background:var(--sf)}
.acts input:hover{border-color:#D5D5D5}.acts input:focus{outline:none;border-color:var(--ac);box-shadow:inset 0 0 0 1px var(--ac)}select{height:28px;border:1px solid var(--ln);border-radius:6px;background:var(--sf);font-size:12px;padding:0 6px;max-width:100%}.status{height:26px;flex:none;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 16px;background:var(--sf);border-top:1px solid var(--ln);font-size:11.5px;color:var(--t3);white-space:nowrap;overflow:hidden}.status .r{overflow:hidden;text-overflow:ellipsis}.mask{position:fixed;inset:0;background:rgba(0,0,0,.24);display:none;align-items:center;justify-content:center;z-index:50}
.mask.on{display:flex}.dlg{width:min(760px,94vw);max-height:80vh;display:flex;flex-direction:column;background:var(--sf);border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.12);overflow:hidden}.dh{flex:none;height:48px;display:flex;align-items:center;justify-content:space-between;padding:0 10px 0 16px;border-bottom:1px solid var(--ln2)}.dt{font-size:13.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.db{flex:1;overflow:auto;padding:14px 16px}.df{flex:none;display:flex;align-items:center;justify-content:flex-end;gap:8px;padding:11px 16px;border-top:1px solid var(--ln2);background:var(--sub)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(88px,1fr));gap:8px}.cell{display:flex;flex-direction:column;align-items:center;gap:7px;padding:12px 6px;border:1px solid var(--ln);border-radius:10px;cursor:pointer}.cell:hover{background:var(--hv);border-color:#D8D8D8}.cell.sel{border-color:var(--ac);background:var(--acs);box-shadow:inset 0 0 0 1px var(--ac)}.cell img{width:32px;height:32px}.cell span{font-size:11px;color:var(--t2);max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lnk{display:flex;align-items:center;gap:11px;padding:7px 10px;border:1px solid transparent;border-radius:7px;cursor:pointer}.lnk:hover{background:var(--hv)}.lnk.sel{background:var(--sel);border-color:var(--ac)}.lnk img{width:24px;height:24px;flex:none}.lnk .m{min-width:0;flex:1}.lnk .l1{font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lnk .l2{font-size:11px;color:var(--t3);font-family:var(--mono);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.lvl{flex:1;min-width:0;display:flex;align-items:center;gap:8px;margin-right:auto;font-size:11.5px;color:var(--t2)}.lvl select{flex:1;min-width:0;font-family:var(--mono);font-size:11.5px}.pv{display:flex;align-items:center;gap:16px;padding:6px 0 2px}.pv img{width:64px;height:64px;flex:none}.pv .l1{font-size:12.5px;word-break:break-all}
.pv .l2{font-size:11px;color:var(--t3);margin-top:3px;font-family:var(--mono);word-break:break-all}.toast{position:fixed;left:50%;bottom:34px;transform:translate(-50%,6px);background:#1F1F1F;color:#FFF;font-size:12px;padding:8px 14px;border-radius:7px;opacity:0;pointer-events:none;z-index:60;transition:opacity 120ms,transform 120ms;max-width:78vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.toast.on{opacity:1;transform:translate(-50%,0)}::-webkit-scrollbar{width:12px;height:12px}::-webkit-scrollbar-thumb{background:#D2D2D2;border:4px solid var(--sf);border-radius:8px}::-webkit-scrollbar-thumb:hover{background:#BDBDBD}
</style>
</head>
<body>
<header class="top">
  <div class="brand">
    <svg class="i mark" viewBox="0 0 16 16"><path d="M2.5 5.5h11M2.5 10.5h11M6 3.2v4.6M10 8.2v4.6"/></svg>
    <span>图标快速修改</span>
  </div>
  <nav class="crumbs" id="crumbs"></nav>
  <div class="tools">
    <button class="iconbtn" id="btnRefresh" title="刷新（F5）"><svg class="i" viewBox="0 0 16 16"><path d="M13 8a5 5 0 1 1-1.6-3.7M13.2 2.6v3.2h-3.2"/></svg></button>
    <button class="btn" id="btnGoto"><svg class="i" viewBox="0 0 16 16"><path d="M2 5.5A1.5 1.5 0 0 1 3.5 4h2.4l1.3 1.5h5.3A1.5 1.5 0 0 1 14 7v4.5A1.5 1.5 0 0 1 12.5 13h-9A1.5 1.5 0 0 1 2 11.5z"/></svg>跳转到</button>
    <button class="btn" id="btnLnk"><svg class="i" viewBox="0 0 16 16"><path d="M6.6 9.4l2.8-2.8M6.9 5.2l1-1a2.32 2.32 0 0 1 3.3 3.3l-1 1M9.1 10.8l-1 1a2.32 2.32 0 0 1-3.3-3.3l1-1"/></svg>快捷方式</button>
  </div>
</header>
<div class="pathbar" id="pathbar">此电脑</div>
<main class="main">
  <section class="list">
    <div class="thead"><div class="c">名称</div><div class="ty">类型</div><div class="sz">大小</div></div>
    <div class="rows" id="rows" tabindex="0"></div>
  </section>
  <aside class="panel" id="panel"></aside>
</main>
<div class="status"><span id="stCount">0 个项目</span><span class="r" id="stSel"></span></div>
<div class="mask" id="mask"><div class="dlg">
  <div class="dh"><div class="dt" id="dlgTitle"></div>
  <button class="iconbtn" id="dlgClose"><svg class="i" viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8"/></svg></button></div>
  <div class="db" id="dlgBody"></div><div class="df" id="dlgFoot"></div>
</div></div>
<div class="toast" id="toast"></div>
<script>const $ = id => document.getElementById(id);
const esc = s => { const d = document.createElement('div'); d.textContent = s == null ? '' : String(s); return d.innerHTML };
const ic = (p, dir, sz, v) => `/icon?path=${encodeURIComponent(p)}${dir ? '&folder=1' : ''}&size=${sz}&v=${v || 0}`;
const dead = el => el.classList.add('dead');
const SZ = ['B', 'KB', 'MB', 'GB', 'TB'];
const fmt = n => { if (!n || n < 0) return ''; let i = 0, v = n; while (v >= 1024 && i < 4) { v /= 1024; i++ } return (i ? (v >= 100 ? Math.round(v) : v.toFixed(1)) : Math.round(v)) + ' ' + SZ[i] };
const P = {
  folder: 'M2 5.5A1.5 1.5 0 0 1 3.5 4h2.4l1.3 1.5h5.3A1.5 1.5 0 0 1 14 7v4.5A1.5 1.5 0 0 1 12.5 13h-9A1.5 1.5 0 0 1 2 11.5z',
  image: 'M2 4.5h12v7H2zM2 9.6l3.2-2.6 2.6 2.1 2.1-1.6L14 9.8',
  search: 'M7.2 3a4.2 4.2 0 1 0 0 8.4 4.2 4.2 0 0 0 0-8.4M10.4 10.4L13.5 13.5',
  link: 'M6.6 9.4l2.8-2.8M6.9 5.2l1-1a2.32 2.32 0 0 1 3.3 3.3l-1 1M9.1 10.8l-1 1a2.32 2.32 0 0 1-3.3-3.3l1-1',
  trash: 'M3.5 5h9M6.2 5V3.6h3.6V5M5 5l.5 7.6h5L11 5',
  chev: 'M6.5 3.6L10 8l-3.5 4.4'
};
const svg = n => `<svg class="i" viewBox="0 0 16 16"><path d="${P[n] || ''}"/></svg>`;
const TYPES = { 2: '可移动磁盘', 3: '本地磁盘', 4: '网络驱动器', 5: '光驱', 1: '未就绪' };
const kind = it => it.kind === 'drive' ? (TYPES[it.dtype] || '本地磁盘')
  : it.is_dir ? '文件夹' : it.ext === 'exe' ? '应用程序' : it.ext ? it.ext.toUpperCase() + ' 文件' : '文件';
let cur = '', items = [], sel = -1, toastT = null;
function say(msg) {
  const t = $('toast');
  t.textContent = msg; t.classList.add('on');
  clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), 2200);
}
function parts(p) {
  const s = String(p || '').replace(/[\\/]+$/, '');
  return s ? s.split(/[\\/]/).filter(Boolean) : [];
}
const join = a => { const s = a.join('\\'); return a.length === 1 && s.length === 2 ? s + '\\' : s };
function crumbs() {
  const c = $('crumbs'), ps = parts(cur);
  c.innerHTML = '';
  const mk = (txt, target, isCur) => {
    const el = document.createElement(isCur ? 'span' : 'a');
    el.textContent = txt;
    el.className = isCur ? 'cur' : '';
    if (isCur) return el;
    el.href = '#'; el.onclick = e => { e.preventDefault(); go(target) };
    return el;
  };
  c.appendChild(mk('此电脑', '', !ps.length));
  ps.forEach((n, i) => {
    const sep = document.createElement('span');
    sep.className = 'sep'; sep.innerHTML = svg('chev');
    c.appendChild(sep);
    c.appendChild(mk(n, join(ps.slice(0, i + 1)), i === ps.length - 1));
  });
  const pb = $('pathbar');
  pb.style.display = cur ? 'flex' : 'none';
  pb.textContent = pb.title = cur;
}
function status() {
  $('stCount').textContent = items.length + ' 个项目';
  const it = sel >= 0 ? items[sel] : null;
  $('stSel').textContent = it ? [it.display || it.name, kind(it), it.is_dir ? '' : fmt(it.size)].filter(Boolean).join(' · ')
    : (cur ? '' : '选择盘符开始');
}
function rows() {
  const box = $('rows');
  if (!items.length) { box.innerHTML = '<div class="empty">这里没有内容</div>'; status(); return }
  box.innerHTML = items.map((it, i) => {
    let name = it.display || it.name, sub = '';
    if (it.kind === 'drive') {
      name = (it.label || '本地磁盘') + ` (${it.letter})`;
      if (it.total) sub = `可用 ${fmt(it.free)}，共 ${fmt(it.total)}`;
    } else if (it.is_dir && it.display && it.display !== it.name) sub = '真实名 ' + it.name;
    return `<div class="row" data-i="${i}"> <div class="c"><span class="ico"><img src="${it.d ? 'data:image/png;base64,' + it.d : ic(it.path, it.is_dir, 16, it.ver)}" onerror="dead(this)" alt=""></span> <span class="nm"><span class="n1">${esc(name)}${it.has_ini ? '<span class="pill">已修改</span>' : ''}</span> ${sub ? `<span class="n2">${esc(sub)}</span>` : ''}</span></div> <div class="ty">${esc(kind(it))}</div> <div class="sz">${it.is_dir ? '' : esc(fmt(it.size))}</div></div>`;
  }).join('');
  status();
}
async function go(path) {
  cur = path || ''; sel = -1;
  crumbs(); $('rows').innerHTML = '<div class="empty">加载中</div>';
  let j;
  try {
    j = await (await fetch('/api/browse?path=' + encodeURIComponent(cur), { cache: 'no-store' })).json();
  } catch (e) {
    $('rows').innerHTML = '<div class="empty">连不上本地服务，脚本可能已退出</div>';
    items = []; status(); detail(); return;
  }
  items = j.items || [];
  if (!j.ok) {
    $('rows').innerHTML = `<div class="empty">${esc(j.msg || '打不开这个位置')}</div>`;
    status(); detail(); return;
  }
  rows(); detail();
}
function pick(i) {
  sel = i;
  document.querySelectorAll('#rows .row').forEach(r => r.classList.toggle('sel', +r.dataset.i === i));
  detail(); status();
}
const now = () => (sel >= 0 ? items[sel] : null);
function detail() {
  const p = $('panel'), it = now();
  if (!it) {
    p.innerHTML = `<div class="ph"><div><div class="nm">未选择</div> <div class="mt">单击左侧条目查看详情与操作</div></div></div> <div class="acts flat"><div class="cap">快捷键</div> <div class="mt" style="color:var(--t3);line-height:1.95">双击 / Enter 进入目录<br>Backspace 返回上级<br>F5 刷新列表</div></div>`;
    return;
  }
  const dir = it.is_dir;
  let src = '<dd>系统默认图标</dd>';
  if (it.icon) {
    const sp = String(it.icon).split('\\'), nm = sp.pop() || it.icon;
    src = `<dd class="m">${esc(nm)}<div class="dim">${esc(sp.join('\\') + '\\')}</div></dd>`;
  }
  const acts = dir
    ? `<div><button class="btn w" data-a="enter">${svg('folder')}进入此文件夹</button></div> <div class="pair"><button class="btn" data-a="pick">${svg('image')}更换图标</button> <button class="btn" data-a="scan">${svg('search')}扫描子目录</button></div> <div class="hr"></div> <div><div class="cap" style="margin-bottom:6px">显示名</div><div class="pair"> <input id="nameInput" placeholder="留空恢复原名" value="${esc(it.display || '')}"> <button class="btn primary" data-a="name">应用</button></div></div> <div class="hr"></div> <button class="btn w" data-a="lnk">${svg('link')}从快捷方式取图标</button> ${it.has_ini ? `<button class="btn w ghost" data-a="reset">${svg('trash')}清除自定义</button>` : ''}`
    : `<button class="btn w" data-a="find">在资源管理器中定位</button>`;
  p.innerHTML = `<div class="ph"><img src="${ic(it.path, dir, 44, it.ver)}" onerror="dead(this)" alt=""> <div style="min-width:0"><div class="nm">${esc(it.display || it.name)}${it.has_ini ? '<span class="pill">已修改</span>' : ''}</div> <div class="mt">${esc(kind(it))}</div><div class="mt p">${esc(it.path)}</div></div></div> <dl class="fields"><dt>真实名称</dt><dd>${esc(it.name)}</dd> <dt>显示名</dt><dd>${it.display ? esc(it.display) : '与真实名称一致'}</dd> <dt>当前图标</dt>${src}</dl> <div class="acts">${acts}</div>`;
  p.querySelectorAll('[data-a]').forEach(b => b.onclick = () => act(b.dataset.a, it));
}
const post = async (u, b) => {
  try {
    return await (await fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) })).json();
  } catch (e) { return { ok: false, msg: '请求失败' } }
};
async function reload(keep) {
  const want = keep || cur;
  await go(cur);
  const i = items.findIndex(x => x.path === want);
  if (i >= 0) pick(i);
}
async function act(a, it) {
  if (a === 'enter') return go(it.path);
  if (a === 'find') return post('/api/open', { path: it.path });
  if (a === 'reset') {
    const r = await post('/api/reset', { folder: it.path });
    say(r.ok ? '已清除自定义' : '失败'); if (r.ok) reload(it.path); return;
  }
  if (a === 'name') {
    const v = ($('nameInput') || {}).value || '', r = await post('/api/set_display', { folder: it.path, display: v.trim() });
    say(r.ok ? (v.trim() ? '显示名已更新' : '已恢复原名') : '失败：' + (r.msg || ''));
    if (r.ok) reload(it.path); return;
  }
  if (a === 'pick') {
    const j = await (await fetch('/api/pick_icon_file')).json();
    if (!j.path) return;
    dlg('更换图标 · ' + it.name, `<div class="pv"><img src="${ic(j.path, false, 64, 0)}" onerror="dead(this)" alt=""> <div><div class="l1">${esc(j.path.split('\\').pop())}</div><div class="l2">${esc(j.path)}</div></div></div>`,
      '<button class="btn" data-x>取消</button><button class="btn primary" id="okIcon">应用</button>');
    $('okIcon').onclick = async () => {
      const r = await post('/api/set_icon', { folder: it.path, icon: j.path });
      close(); say(r.ok ? '已应用图标' : '失败：' + (r.msg || ''));
      if (r.ok) reload(it.path);
    };
    return;
  }
  if (a === 'scan') return scan(it);
  if (a === 'lnk') return shortcuts(it.path);
}
function dlg(title, body, foot) {
  $('dlgTitle').textContent = title;
  $('dlgBody').innerHTML = body;
  $('dlgFoot').innerHTML = foot || '';
  $('dlgFoot').querySelectorAll('[data-x]').forEach(b => b.onclick = close);
  $('mask').classList.add('on');
}
const body = h => $('dlgBody').innerHTML = h;
const foot = h => { $('dlgFoot').innerHTML = h; $('dlgFoot').querySelectorAll('[data-x]').forEach(b => b.onclick = close) };
const close = () => $('mask').classList.remove('on');
const mark = (sel, list) => document.querySelectorAll(sel).forEach(e => e.classList.toggle('sel', list.indexOf(e) >= 0));
async function scan(it) {
  dlg('扫描子目录 · ' + it.name, '<div class="empty">正在扫描…</div>', '<button class="btn" data-x>取消</button>');
  const list = await (await fetch('/api/search_icons?folder=' + encodeURIComponent(it.path))).json();
  if (!list.length) return body('<div class="empty">该目录及子目录中没有可提取图标的文件</div>');
  body('<div class="grid">' + list.map((f, i) =>
    `<div class="cell" data-i="${i}" title="${esc(f.rel || f.abs)}"><img src="${ic(f.abs, false, 32, 0)}" onerror="dead(this)" alt=""> <span>${esc(f.name)}</span></div>`).join('') + '</div>');
  foot('<button class="btn" data-x>取消</button><button class="btn primary" id="okScan" disabled>应用到当前文件夹</button>');
  let curSel = -1;
  $('dlgBody').querySelectorAll('.cell').forEach(el => el.onclick = () => {
    curSel = +el.dataset.i;
    mark('#dlgBody .cell', [el]);
    $('okScan').disabled = false;
  });
  $('okScan').onclick = async () => {
    const r = await post('/api/set_icon', { folder: it.path, icon: list[curSel].abs });
    close(); say(r.ok ? '已应用图标' : '失败：' + (r.msg || ''));
    if (r.ok) reload(it.path);
  };
}
async function shortcuts(pre) {
  dlg('从快捷方式取图标', '<div class="empty">正在读取快捷方式…</div>', '<button class="btn" data-x>取消</button>');
  const list = await (await fetch('/api/shortcuts')).json();
  if (!list.length) return body('<div class="empty">没有找到可用的快捷方式</div>');
  body(list.map((s, i) => `<div class="lnk" data-i="${i}"><img src="${ic(s.target, false, 24, 0)}" onerror="dead(this)" alt=""> <div class="m"><div class="l1">${esc(s.name)}</div><div class="l2">${esc(s.target)}</div></div></div>`).join(''));
  foot(`<div class="lvl">套用到<select id="lvl"></select></div> <button class="btn" data-x>取消</button><button class="btn primary" id="okLnk" disabled>应用</button>`);
  let curSel = -1;
  $('dlgBody').querySelectorAll('.lnk').forEach(el => el.onclick = () => {
    curSel = +el.dataset.i;
    mark('#dlgBody .lnk', [el]);
    $('lvl').innerHTML = list[curSel].ancestors.map(a => `<option>${esc(a)}</option>`).join('');
    if (pre) {
      const i = list[curSel].ancestors.findIndex(a => a.toLowerCase() === pre.toLowerCase());
      if (i >= 0) $('lvl').selectedIndex = i;
    }
    $('okLnk').disabled = false;
  });
  $('okLnk').onclick = async () => {
    const target = $('lvl').value;
    const r = await post('/api/set_icon', { folder: target, icon: list[curSel].target });
    close(); say(r.ok ? '已套用到 ' + target : '失败：' + (r.msg || ''));
    if (r.ok) reload(target);
  };
}
function up() {
  const ps = parts(cur);
  go(ps.length <= 1 ? '' : join(ps.slice(0, -1)));
}
$('rows').addEventListener('click', e => {
  const r = e.target.closest('.row');
  if (r) pick(+r.dataset.i);
});
$('rows').addEventListener('dblclick', e => {
  const r = e.target.closest('.row'), it = r && items[+r.dataset.i];
  if (!it) return;
  it.is_dir ? go(it.path) : post('/api/open', { path: it.path });
});
$('mask').addEventListener('click', e => { if (e.target === $('mask')) close() });
$('dlgClose').onclick = close;
document.addEventListener('keydown', e => {
  const tag = (e.target.tagName || '').toUpperCase();
  if (e.key === 'Escape') return close();
  if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || $('mask').classList.contains('on')) return;
  if (e.key === 'F5') { e.preventDefault(); return reload() }
  if (e.key === 'Backspace') { e.preventDefault(); return up() }
  if (e.key === 'Enter') {
    const it = now();
    if (!it) return;
    return it.is_dir ? go(it.path) : post('/api/open', { path: it.path });
  }
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  if (!items.length) return;
  e.preventDefault();
  const n = Math.min(Math.max(sel + (e.key === 'ArrowDown' ? 1 : -1), 0), items.length - 1);
  pick(n);
  const el = document.querySelector(`#rows .row[data-i="${n}"]`);
  if (el) el.scrollIntoView({ block: 'nearest' });
});
$('btnRefresh').onclick = () => reload();
$('btnGoto').onclick = async () => {
  const j = await (await fetch('/api/pick_folder')).json();
  if (j.path) go(j.path);
};
$('btnLnk').onclick = () => shortcuts(cur.length > 3 ? cur : '');
go(new URLSearchParams(location.search).get('start') || '');
</script>
</body>
</html>'''

def selftest():
    """--selftest：不占端口、不提权，直接跑一遍后端接口，供 CI 冒烟"""
    c = app.test_client()
    ok = True

    def check(name, cond, extra=''):
        nonlocal ok
        print(('  PASS  ' if cond else '  FAIL  ') + name, extra)
        ok = ok and bool(cond)

    r = c.get('/api/drives')
    check('/api/drives', r.status_code == 200 and r.get_json(), r.get_json())
    r = c.get('/api/browse')
    j = r.get_json() or {}
    check('/api/browse 根', r.status_code == 200 and j.get('ok') and len(j['items']) >= 1, f"{len(j.get('items', []))} 个盘符")
    r = c.get('/')
    check('/ 首页', r.status_code == 200 and b'<html' in r.data.lower(), f'{len(r.data)} 字节')
    r = c.get('/icon?path=C:\\&folder=1&size=16')
    check('/icon 盘符', r.status_code == 200 and r.data[:4] == b'\x89PNG', f'{len(r.data)} 字节')
    r = c.get('/api/shortcuts')
    check('/api/shortcuts', r.status_code == 200, f'{len(r.get_json() or [])} 条')
    print('\nSELFTEST', 'OK' if ok else 'FAILED')
    return 0 if ok else 1

def main():
    if getattr(sys, 'frozen', False):
        try:
            K32.SetConsoleOutputCP(65001)
            K32.SetConsoleCP(65001)
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except Exception:
            pass
    if '--selftest' in sys.argv:
        return sys.exit(selftest())
    need_admin()
    try:
        K32.SetConsoleTitleW(f'图标快速修改 · 127.0.0.1:{PORT} · 关闭窗口即退出')
    except Exception:
        pass
    threading.Thread(target=lambda: (__import__('time').sleep(0.6),
                                     webbrowser.open(f'http://127.0.0.1:{PORT}/'))[1], daemon=True).start()
    app.run(host='127.0.0.1', port=PORT, debug=False, use_reloader=False, threaded=True)

if __name__ == '__main__': main()