# HelloNeko V0.41

Windows 10/11 x64 用户下载 HelloNeko-V0.41-Windows-x64.exe，双击后等待默认浏览器打开。首次启动会解压内置运行时，无需管理员权限、Python、Blender 或 API 密钥。该构建未签名，请从本项目 Releases 下载并核对 SHA-256。

- 拖入本机 GLB，使用 3D 视口、圈注工单、创作记忆与本地参数试做。
- 点击创作记忆标题左侧的双箭头收起侧栏，点击右侧竖条重新展开。
- 社区市场可浏览知识和插件两个空栏目，可在当前浏览器保存文字草稿。网络账号、发信、好友、聊天和云上传尚未在公开版开放。不会连接开发机的 SSH 隧道。
- 点击创作记忆下方的「关闭服务」退出。仅关闭浏览器标签页不会停止本地服务，重新双击可回到工作台。
- 数据保存在 %LOCALAPPDATA%\HelloNeko\Studio\data。移机前先关服务，再备份该目录。浏览器内的市场草稿需单独保留。不要把个人数据目录打包分享。
- 本机端口默认为 18768，冲突时使用空闲端口。程序文件展开到同级的 V0.41 版本目录。删除版本目录不会清除 data 中的本地记忆。

## 从源码构建

在 Windows x64 上安装 CPython 3.14、Git、.NET Framework 4.8 和 requirements.txt 中的依赖。在仓库根目录运行 `python packaging/windows/build.py`，输出到 dist。构建命令仅收集指定目录中由 Git 跟踪的应用文件，运行内置记忆沙盒验收。Python 和各依赖的许可文件随运行时保留。保留上游项目的 LICENSE、NOTICE 及字体许可。

源码用户仍可从仓库根目录运行 Start.cmd。完整 AI 流水线与 Blender 工具保持独立，详见仓库 README。
