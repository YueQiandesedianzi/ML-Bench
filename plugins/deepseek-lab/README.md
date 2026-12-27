# ML Bench · DeepSeek Harness Web 插件

在 Harness 左侧点 **ML Bench**，即可在主区域打开实验树和 V5 画布。工作台自己管理提问、分支、结果与文件。切换到其他 Harness 面板时，尚未提交的输入和未保存的画布编辑可能丢失。已保存的实验保留在工作台本机目录中。

此插件使用根级 `main` 面板和 `sidebar.panellist` 导航入口。它不需要创建 Harness 会话，不读取原生对话、草稿或凭据，不会把实验发给 Harness 的模型。原有的[项目回放插件](../deepseek-workbench/README.md)仍用于历史案例和预检，可独立使用。

## 方式一 · 临时加载

以下命令在 **ML Bench 仓库根目录** 运行。先按[主 README](../../README.md)准备 Python 环境。测试环境使用 Python 3.12、Node.js 24.24、Harness Web 0.3.0-rc.5 和 Chromium。

已有 `dsh` 命令时，确认 3080 和 8772 端口空闲后即可从仓库启动。

```sh
python lab.py --harness
```

仅此次启动会加载本地插件。若命令不在 PATH，可用 `--dsh` 指定入口。如果还没有安装 DSH，可用以下两条命令在仓库外单独安装并启动已验证的版本。

```sh
npm install --prefix ../mlbench-dsh-runtime --no-save @deepseek-ai/dsh@0.3.0-rc.5
python lab.py --harness --dsh "../mlbench-dsh-runtime/node_modules/@deepseek-ai/dsh/lib/bin.js"
```

使用终端提供的 Harness 本机地址进入。首次使用请阅读预览说明，选中左侧 **ML Bench**。如果收起了导航栏，可以先展开。按 Ctrl+C 停止本轮启动的服务。启动器使用临时 `--patch`，不会将本插件永久添加到 Web 配置中。

## 方式二 · 长期安装到 Web 配置

仅在需要将插件保留在 Harness 导航栏时使用。此方式会更改相应 Web 配置中的插件列表，通常需要可用的 pnpm。不要同时使用临时加载方式。

1. 在一个终端运行 `python lab.py --allow-harness-frame`。保持运行。
2. 在另一终端执行 `dsh web --host 127.0.0.1 --port 3080`，使用它提供的本机入口。
3. 在「插件 → 添加插件」中输入本仓库 `plugins/deepseek-lab` 文件夹的**本机绝对路径**。核对包名 `@local/ml-bench-lab`，确认安装并点「立即启用」。如果已安装，可在已安装插件中启用该包。按宿主提示刷新或重启。
4. 在左侧点 **ML Bench**。本地链接安装后请保留原插件目录。下次使用只需启动前两步的服务。停用和卸载可通过 Harness 的插件管理完成，不会删除工作台存档。

## 数据、模型与排查

- 两种运行方式通过同一个 `http://127.0.0.1:8772/lab` 页面提供工作台。插件只在 `http://127.0.0.1:3080` 的 Harness Web 中注册。遇到空白页，请确认工作台已启动并允许该来源嵌入，端口和地址完全匹配。普通独立服务默认禁止跨来源嵌入。
- 复用同一份实验树时，为各次启动选用相同的 `--workspace` 目录。Harness 左侧的原生工作区和会话选择不会更改此目录。关闭浏览器标签或卸载插件不等于删除分支。
- 默认运行本地规则。需要在线模型时，按主 README 配置工作台专用的 `ML_BENCH_API_KEY` 并在 **Python** 启动命令上追加 `--ai deepseek`。临时启动器不会将该专用变量传给 Harness 子进程。长期安装时请只在 Python 服务的终端配置变量。请勿分享带有登录参数的 Harness 启动地址。
- 此处仅验证本机 Harness Web。桌面客户端、反向代理、远程部署和其他版本未验证。

## 本地测试

```sh
node --test plugins/deepseek-lab/client.test.mjs
python plugins/deepseek-lab/test_launch.py
```

以上测试覆盖客户端注册、来源限制、插件卸载、临时启动参数、密钥隔离和 Windows npm 命令入口的路径解析。运行测试无需联网或配置真实密钥。
