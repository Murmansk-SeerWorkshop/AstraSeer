# macOS 公开项目交接

这里开发文字模拟器、看板和可复核的公开战斗规则。模型研发使用独立私有仓库和独立目录。请勿在这个克隆中添加私库远端、恢复旧训练分支、合并私有提交或保存模型产物。详细边界见[四窗口说明](modules/README.md)和[非商业许可](../LICENSE)。

## 取得当前公开版

已有克隆先运行 `git status -sb`、`git branch --show-current` 和 `git remote -v`。如果保留了旧的私有研发草稿，先留在原处，在另一个目录全新克隆以免混入。不要强推或重置未提交的工作。

如果当前在干净的公开 `main` 分支，且 `origin` 指向本项目改名前的公开仓库，可在原目录更新地址并同步推送检查。使用 SSH 时将下方 URL 换成 `git@github.com:Yozakur4/AstraSeer.git`。

```sh
git remote set-url origin https://github.com/Yozakur4/AstraSeer.git
git remote -v
git fetch origin
git merge --ff-only origin/main
```

检查 `git remote -v` 列出的拉取和推送地址均指向 `Yozakur4/AstraSeer`。首次下载请执行下面的命令。

```sh
git clone https://github.com/Yozakur4/AstraSeer.git
cd AstraSeer
git config --local core.hooksPath .githooks
git config --get core.hooksPath
git remote get-url --push origin
python3 -B -m tools.check_public
```

在新目录配置一次 Git 钩子。提交前检查暂存的文件内容，推送前核对目的地、分支及待推提交。Git 钩子只对已配置的克隆生效。源码项目按 Python 3.12 验证，Windows 单文件程序在 Windows 构建。

## 启动与验证

终端文字对战和逐回合核对只用标准库。

```sh
python3 -B -m pvp --list
python3 -B -m pvp --both --trace --items
python3 -B -m pvp --experimental --both --left 3237,4950 --right 4468,4422
python3 -B -m tools.audit_field --sweep 32 --html
open "build/field-compare/实战逐回合核对.html"
```

桌面界面需要 PySide6。网页读屏使用 macOS 系统 Vision 和开发工具，可先用 `xcode-select -p` 检查。首次共享窗口时，在系统设置中为浏览器允许所需的屏幕录制权限。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install "PySide6-Essentials>=6.8,<6.11" "numpy>=1.24" "Pillow>=9.1"
open "tools/macos/文字模拟器.command"
```

| 用途 | 本机入口 |
| --- | --- |
| 文字对战和结算回放 | [文字模拟器.command](../tools/macos/文字模拟器.command) |
| 查看窗口、导入录屏 | [战局看板.command](../tools/macos/战局看板.command) |
| 离线菜单 | [启动.command](../tools/macos/启动.command) |
| 手填禁选和队伍参考 | [BP 建议.command](../tools/macos/BP%20建议.command) |

使用本地 Python 和支持 `node --test` 的 Node.js 做回归。部分 Windows 专用用例会跳过。实机结算还有[待核差异](../replays/field/README.md)，请保留原始读数与假设边界。

```sh
QT_QPA_PLATFORM=offscreen .venv/bin/python -X utf8 -B -m unittest discover -q
node --test liveboard/test_model.cjs
.venv/bin/python -B -m tools.audit_trial
.venv/bin/python -B -m tools.check_public
git diff --cached --check
```

更多选项见[模拟器说明](../pvp/README.md)、[看板说明](../liveboard/README.md)、[实战字段](../replays/复现与字段.md)与[开发日志](CHANGELOG.md)。
