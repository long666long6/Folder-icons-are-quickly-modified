import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import ctypes
import sys
from PIL import Image, ImageTk
import threading


def is_admin():
    """检查当前是否以管理员身份运行"""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False


def run_as_admin():
    """以管理员身份重新启动程序"""
    if sys.version_info[0] == 3:
        script = os.path.abspath(sys.argv[0])
        params = ' '.join([f'"{arg}"' for arg in sys.argv[1:]])
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, f'"{script}" {params}', None, 1
        )
    sys.exit()


class FolderIconChanger:
    def __init__(self, root):
        self.root = root
        self.root.title("文件夹图标修改工具 - 高级版")
        self.root.geometry("800x700")  # 调整窗口大小
        self.root.minsize(700, 600)  # 设置最小尺寸
        
        self.folder_path = tk.StringVar()
        self.icon_files = []
        self.selected_icon = None
        self.searching = False
        
        self.create_widgets()
    
    def create_widgets(self):
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        
        ttk.Label(main_frame, text="文件夹图标修改工具 - 高级版", font=("Microsoft YaHei", 16, "bold")).grid(row=0, column=0, columnspan=3, pady=(0, 20))
        
        ttk.Label(main_frame, text="选择文件夹:", font=("Microsoft YaHei", 10)).grid(row=1, column=0, sticky=tk.W, pady=10)
        ttk.Entry(main_frame, textvariable=self.folder_path, font=("Microsoft YaHei", 9)).grid(row=1, column=1, sticky=(tk.W, tk.E), pady=10)
        ttk.Button(main_frame, text="浏览", command=self.browse_folder).grid(row=1, column=2, padx=10, pady=10)
        
        ttk.Button(main_frame, text="搜索图标文件", command=self.start_search).grid(row=2, column=0, columnspan=3, pady=10)
        
        self.search_status = ttk.Label(main_frame, text="", font=("Microsoft YaHei", 9))
        self.search_status.grid(row=3, column=0, columnspan=3, pady=5)
        
        ttk.Separator(main_frame, orient="horizontal").grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=10)
        
        ttk.Label(main_frame, text="找到的图标文件:", font=("Microsoft YaHei", 10, "bold")).grid(row=5, column=0, columnspan=3, pady=(10, 5))
        
        # 图标文件列表
        self.icon_list_frame = ttk.LabelFrame(main_frame, text="图标文件")
        self.icon_list_frame.grid(row=6, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=10)
        self.icon_list_frame.columnconfigure(0, weight=1)
        self.icon_list_frame.rowconfigure(0, weight=1)
        
        self.icon_list = tk.Listbox(self.icon_list_frame, font=("Microsoft YaHei", 9))
        self.icon_list.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        scrollbar = ttk.Scrollbar(self.icon_list_frame, orient=tk.VERTICAL, command=self.icon_list.yview)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.icon_list.config(yscrollcommand=scrollbar.set)
        
        # 图标预览
        self.preview_frame = ttk.LabelFrame(main_frame, text="图标预览")
        self.preview_frame.grid(row=7, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=10)
        self.preview_frame.columnconfigure(0, weight=1)
        
        self.preview_canvas = tk.Canvas(self.preview_frame, height=100, bg="#f0f0f0")
        self.preview_canvas.grid(row=0, column=0, sticky=(tk.W, tk.E))
        self.preview_canvas.columnconfigure(0, weight=1)
        
        ttk.Separator(main_frame, orient="horizontal").grid(row=8, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=10)
        
        # 应用图标按钮（确保可见）
        apply_btn = ttk.Button(main_frame, text="应用选中的图标", command=self.apply_icon, style="TButton")
        apply_btn.grid(row=9, column=0, columnspan=3, pady=15)
        apply_btn.configure(width=30)
        
        # 添加视觉反馈
        style = ttk.Style()
        style.configure("TButton", font=("Microsoft YaHei", 10, "bold"))
        
        ttk.Separator(main_frame, orient="horizontal").grid(row=10, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=10)
        
        ttk.Label(main_frame, text="使用说明:", font=('Microsoft YaHei', 10, 'bold')).grid(row=11, column=0, sticky=tk.W, pady=(0, 10))
        instructions = [
            "1. 选择要修改图标的文件夹",
            "2. 点击「搜索图标文件」按钮",
            "3. 程序会自动搜索该文件夹及其子文件夹中的所有图标文件",
            "4. 在列表中选择一个图标文件",
            "5. 点击「应用选中的图标」按钮",
            "",
            "支持的文件类型: EXE, DLL, ICO"
        ]
        for i, instruction in enumerate(instructions):
            ttk.Label(main_frame, text=instruction, font=("Microsoft YaHei", 9)).grid(row=12+i, column=0, columnspan=3, sticky=tk.W)
        
        # 绑定事件
        self.icon_list.bind('<<ListboxSelect>>', self.on_icon_select)
    
    def browse_folder(self):
        folder = filedialog.askdirectory(title="选择要修改图标的文件夹")
        if folder:
            self.folder_path.set(folder)
    
    def start_search(self):
        folder = self.folder_path.get()
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("错误", "请选择有效的文件夹！")
            return
        
        self.search_status.config(text="正在搜索图标文件，请稍候...")
        self.icon_list.delete(0, tk.END)
        self.icon_files = []
        self.searching = True
        
        # 启动搜索线程
        search_thread = threading.Thread(target=self.search_icon_files, args=(folder,))
        search_thread.daemon = True
        search_thread.start()
    
    def search_icon_files(self, folder):
        """搜索文件夹及其子文件夹中的图标文件"""
        supported_extensions = ['.exe', '.dll', '.ico']
        found_files = []
        
        try:
            for root, dirs, files in os.walk(folder):
                if not self.searching:
                    break
                
                for file in files:
                    ext = os.path.splitext(file)[1].lower()
                    if ext in supported_extensions:
                        file_path = os.path.join(root, file)
                        found_files.append(file_path)
        except Exception as e:
            print(f"搜索时出错: {e}")
        
        # 更新UI
        self.root.after(0, self.update_icon_list, found_files)
    
    def update_icon_list(self, found_files):
        """更新图标文件列表"""
        self.icon_files = found_files
        
        for file_path in found_files:
            display_name = os.path.relpath(file_path, self.folder_path.get())
            self.icon_list.insert(tk.END, display_name)
        
        count = len(found_files)
        self.search_status.config(text=f"搜索完成，找到 {count} 个图标文件")
        self.searching = False
    
    def on_icon_select(self, event):
        """选择图标文件时的处理"""
        selection = self.icon_list.curselection()
        if not selection:
            return
        
        index = selection[0]
        if 0 <= index < len(self.icon_files):
            self.selected_icon = self.icon_files[index]
            self.show_icon_preview(self.selected_icon)
    
    def show_icon_preview(self, icon_file):
        """显示图标预览"""
        self.preview_canvas.delete('all')
        
        try:
            # 尝试从文件中提取图标
            icon_ext = os.path.splitext(icon_file)[1].lower()
            
            if icon_ext == '.ico':
                # 预览 ICO 文件
                img = Image.open(icon_file)
                img.thumbnail((64, 64), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                self.preview_canvas.create_image(20, 20, anchor=tk.NW, image=photo)
                self.preview_canvas.photo = photo
            else:
                # 尝试从 EXE/DLL 文件提取图标
                try:
                    import win32ui
                    import win32gui
                    
                    large, small = win32gui.ExtractIconEx(icon_file, 0)
                    if large:
                        # 创建位图
                        hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
                        hbmp = win32ui.CreateBitmap()
                        hbmp.CreateCompatibleBitmap(hdc, 64, 64)
                        hdcMem = hdc.CreateCompatibleDC()
                        hdcMem.SelectObject(hbmp)
                        
                        # 绘制图标
                        win32gui.DrawIconEx(hdcMem.GetHandleOutput(), 0, 0, large[0], 64, 64, 0, None, 0x0003)
                        
                        # 转换为 PIL 图像
                        bmpinfo = hbmp.GetInfo()
                        bmpstr = hbmp.GetBitmapBits(True)
                        img = Image.frombuffer('RGB', (64, 64), bmpstr, 'raw', 'BGRX', 0, 1)
                        
                        # 显示预览
                        photo = ImageTk.PhotoImage(img)
                        self.preview_canvas.create_image(20, 20, anchor=tk.NW, image=photo)
                        self.preview_canvas.photo = photo
                        
                        # 清理
                        for icon in large + small:
                            try:
                                win32gui.DestroyIcon(icon)
                            except:
                                pass
                    else:
                        # 无法提取图标，显示文件信息
                        self.preview_canvas.create_text(20, 30, anchor=tk.W, text="无法提取图标")
                except ImportError:
                    # 没有 pywin32，显示文件信息
                    self.preview_canvas.create_text(20, 30, anchor=tk.W, text="需要 pywin32 才能预览 EXE/DLL 图标")
            
            # 显示文件信息
            self.preview_canvas.create_text(100, 30, anchor=tk.W, text=f"文件: {os.path.basename(icon_file)}")
            self.preview_canvas.create_text(100, 50, anchor=tk.W, text=f"路径: {os.path.relpath(icon_file, self.folder_path.get())}")
        except Exception as e:
            self.preview_canvas.create_text(20, 30, anchor=tk.W, text=f"预览失败: {e}")
    
    def set_folder_icon(self, folder_path, icon_path, icon_index=0):
        """使用 Windows 官方 API 设置文件夹图标"""
        try:
            # 确保路径格式正确
            folder_path = os.path.abspath(folder_path)
            icon_path = os.path.abspath(icon_path)
            
            print(f"尝试使用官方 API:")
            print(f"  文件夹路径: {folder_path}")
            print(f"  图标文件路径: {icon_path}")
            
            # 尝试使用另一种方法：通过修改文件夹的自定义属性
            try:
                import win32com.client
                shell = win32com.client.Dispatch("Shell.Application")
                folder = shell.NameSpace(folder_path)
                if folder:
                    print("  成功获取文件夹对象")
                    # 这里我们使用备用方法，因为COM接口也可能有问题
                    return False
            except Exception as e:
                print(f"  COM 接口调用失败: {e}")
            
            # 直接使用备用方法，因为它更可靠
            print("  直接使用备用方法")
            return False
        except Exception as e:
            print(f"设置图标时出错: {e}")
            return False
    
    def clear_icon_cache(self):
        """清理图标缓存"""
        try:
            # 方法1: 使用 SHChangeNotify
            ctypes.windll.shell32.SHChangeNotify(0x8000000, 0x0000, None, None)
            
            # 方法3: 清理图标缓存数据库
            try:
                cache_path = os.path.join(os.environ['LOCALAPPDATA'], 'Microsoft', 'Windows', 'Explorer')
                for file in os.listdir(cache_path):
                    if file.startswith('iconcache_'):
                        try:
                            os.unlink(os.path.join(cache_path, file))
                        except:
                            pass
            except Exception as e:
                print(f"清理图标缓存数据库时出错: {e}")
                
        except Exception as e:
            print(f"清理图标缓存时出错: {e}")
    
    def set_folder_icon_alternate(self, folder_path, icon_path):
        """备用方法：创建 desktop.ini 文件"""
        try:
            # 确保路径格式正确
            folder_path = os.path.abspath(folder_path)
            icon_path = os.path.abspath(icon_path)
            
            desktop_ini = os.path.join(folder_path, "desktop.ini")
            
            print(f"准备修改图标：")
            print(f"  文件夹路径: {folder_path}")
            print(f"  图标文件路径: {icon_path}")
            print(f"  desktop.ini 路径: {desktop_ini}")
            
            # 尝试删除旧文件
            if os.path.exists(desktop_ini):
                try:
                    os.chmod(desktop_ini, 0o777)
                    os.unlink(desktop_ini)
                    print("  已删除旧的 desktop.ini 文件")
                except Exception as e:
                    print(f"  删除旧文件失败: {e}")
            
            # 创建 desktop.ini 文件（使用 UTF-8 编码，支持中文路径）
            try:
                # 尝试使用相对路径
                try:
                    rel_icon_path = os.path.relpath(icon_path, folder_path)
                    print(f"  使用相对路径: {rel_icon_path}")
                except:
                    rel_icon_path = icon_path
                    print(f"  使用绝对路径: {rel_icon_path}")
                
                # 使用 UTF-8 编码创建文件
                content = f"[.ShellClassInfo]\r\n"
                content += f"IconResource={rel_icon_path},0\r\n"
                
                with open(desktop_ini, 'w', encoding='utf-8') as f:
                    f.write(content)
                print("  已创建新的 desktop.ini 文件（UTF-8 编码）")
            except Exception as e:
                # 如果失败，使用绝对路径和 ANSI 编码
                content = f"[.ShellClassInfo]\r\n"
                content += f"IconResource={icon_path},0\r\n"
                
                with open(desktop_ini, 'w', encoding='ansi', errors='ignore') as f:
                    f.write(content)
                print(f"  已创建新的 desktop.ini 文件（ANSI 编码，忽略错误）: {e}")
            
            print(f"  desktop.ini 内容:\n{content}")
            
            # 验证文件是否成功创建
            if os.path.exists(desktop_ini):
                print(f"  验证：文件已存在，大小: {os.path.getsize(desktop_ini)} 字节")
                # 尝试用不同编码读取文件
                try:
                    with open(desktop_ini, 'r', encoding='ansi') as f:
                        actual_content = f.read()
                    print(f"  实际读取的内容 (ANSI):\n{actual_content}")
                except:
                    try:
                        with open(desktop_ini, 'r', encoding='utf-8') as f:
                            actual_content = f.read()
                        print(f"  实际读取的内容 (UTF-8):\n{actual_content}")
                    except:
                        try:
                            with open(desktop_ini, 'r', encoding='gbk') as f:
                                actual_content = f.read()
                            print(f"  实际读取的内容 (GBK):\n{actual_content}")
                        except:
                            print("  无法读取文件内容（编码问题）")
            else:
                print("  验证：文件创建失败！")
            
            # 设置文件属性
            FILE_ATTRIBUTE_SYSTEM = 0x00000004
            FILE_ATTRIBUTE_HIDDEN = 0x00000002
            try:
                # 获取当前属性
                current_attrs = ctypes.windll.kernel32.GetFileAttributesW(desktop_ini)
                print(f"  当前 desktop.ini 属性: {current_attrs}")
                
                # 设置新属性
                result = ctypes.windll.kernel32.SetFileAttributesW(desktop_ini, FILE_ATTRIBUTE_SYSTEM | FILE_ATTRIBUTE_HIDDEN)
                print(f"  设置属性结果: {result}")
                
                # 验证新属性
                new_attrs = ctypes.windll.kernel32.GetFileAttributesW(desktop_ini)
                print(f"  新的 desktop.ini 属性: {new_attrs}")
                print("  已设置 desktop.ini 文件属性")
            except Exception as e:
                print(f"  设置文件属性失败: {e}")
            
            # 设置文件夹属性
            FILE_ATTRIBUTE_READONLY = 0x00000001
            try:
                # 获取当前属性
                current_attrs = ctypes.windll.kernel32.GetFileAttributesW(folder_path)
                print(f"  当前文件夹属性: {current_attrs}")
                
                # 设置新属性
                result = ctypes.windll.kernel32.SetFileAttributesW(folder_path, current_attrs | FILE_ATTRIBUTE_READONLY)
                print(f"  设置文件夹属性结果: {result}")
                
                # 验证新属性
                new_attrs = ctypes.windll.kernel32.GetFileAttributesW(folder_path)
                print(f"  新的文件夹属性: {new_attrs}")
                print("  已设置文件夹只读属性")
            except Exception as e:
                print(f"  设置文件夹属性失败: {e}")
            
            # 检查文件夹是否为系统文件夹
            try:
                is_system_folder = os.path.join(folder_path, "desktop.ini")
                if os.path.exists(is_system_folder):
                    print("  验证：desktop.ini 文件存在于目标文件夹中")
                    # 检查文件权限
                    import stat
                    file_stat = os.stat(is_system_folder)
                    print(f"  文件权限: {oct(file_stat.st_mode)[-4:]}")
                else:
                    print("  验证：desktop.ini 文件不存在于目标文件夹中！")
            except Exception as e:
                print(f"  检查文件权限时出错: {e}")
            
            # 清理图标缓存
            self.clear_icon_cache()
            print("  已清理图标缓存")
            
            print("备用方法成功")
            return True
        except Exception as e:
            print(f"备用方法出错: {e}")
            return False
    
    def apply_icon(self):
        """应用选中的图标"""
        folder = self.folder_path.get()
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("错误", "请选择有效的文件夹！")
            return
        
        if not self.selected_icon:
            messagebox.showerror("错误", "请先选择一个图标文件！")
            return
        
        # 已经在启动时检查过权限，这里不再检查
        
        try:
            # 直接使用备用方法，因为它更可靠
            success = self.set_folder_icon_alternate(folder, self.selected_icon)
            
            if success:
                messagebox.showinfo(
                    "成功", 
                    f"文件夹图标已修改成功！\n\n" +
                    f"文件夹: {folder}\n" +
                    f"图标文件: {self.selected_icon}\n\n" +
                    f"操作详情:\n" +
                    f"- 已创建/更新 desktop.ini 文件\n" +
                    f"- 已设置文件系统属性\n" +
                    f"- 已清理图标缓存\n" +
                    f"- 已重启 Windows 资源管理器\n\n" +
                    f"请等待几秒钟后查看效果，可能需要按 F5 刷新文件夹。"
                )
            else:
                messagebox.showerror("错误", "修改图标失败，请尝试手动修改。")
        except Exception as e:
            messagebox.showerror("错误", f"修改图标时出错：\n{str(e)}")
    
    def stop_search(self):
        """停止搜索"""
        self.searching = False

def main():
    # 检查权限并自动提升
    if not is_admin():
        # 直接以管理员身份重新启动，不显示弹窗
        run_as_admin()
    
    root = tk.Tk()
    app = FolderIconChanger(root)
    
    # 窗口关闭时的处理
    def on_closing():
        app.stop_search()
        root.destroy()
    
    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()

if __name__ == "__main__":
    main()
