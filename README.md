# 河西社区拓印试压台

老师按纸质示范版登记格版和定位标记。助教按课次取得一张正式试压指令，照实物所见回填。结课员封存齐备的样件，老师可按课次复查实际操作和版源。

## 运行

需要 Python 3.11 和标准库。物化后的完整回归、自动演示、本地服务分别使用以下命令。

```sh
python3 -B check_project.py
python3 -B -m web.server --demo
python3 -B -m web.server --db classroom.sqlite3
```

打开 `http://127.0.0.1:8000/`。自动演示使用测试临时目录和本地临时端口，实际走网页开件、领边带、确认乙、领乙收尾及封样。平时启动会补齐三份课堂样板，保留已有目录和办理记录。可用 `--port` 改本地端口。

## 一次课的流程

1. 老师从首页选择示范纸样，或在纸样编辑器录入新草稿。右侧样板表列出已固定的版号。
2. 老师保存草稿或直接冻结编辑器中的内容。非法格和未知引用在原表单显示，原录入可修改。冻结会新增独立修订。
3. 助教选择确切的版号、填写课次和试压件号。重复提交相同绑定可恢复原件。
4. 助教打开试压台并正式领步。指令卡上的动作、落墨格和读窗用于实物操作。两页重领和刷新均可恢复待结原指令。
5. 助教填写实物完整读数，例如 `[[0,0,"b"]]`。看不到标记时明确填 `[]`。如果没有试压，使用独立的报未压按钮。
6. 回填页给出原指令的办理回执。通过继续入口进入当前试压台。旧表单的等价重投回显原回执，同号改报显示冲突。
7. 结课员在已齐备工作件上封样。末步仅领出时不能封样。
8. 老师从课次清单按原样件号查原版源、实压顺序和读数。新版发布和重启后可照原号复领。

## 格版与录入口径

编辑器接受 JSON。首页可载入完整示范。纸样含 `id`、`title`、`grid`、`marks`、`orientations`、`target` 和按顺序声明的 `actions`。网格由 `width`、`height` 定义。坐标为从左上角起算的 `[x,y]`，左上格为 `[0,0]`。标记含 `id` 和 `cell`。背向含 `id` 和 `transform`，可用 `identity`、`reflect_x`、`reflect_y`、`rotate_180`。背向映射标记和指定印区，动作各格已使用操作者坐标。

动作含 `id` 和落墨数组 `ink`。可选 `requires_ink`、`requires_blank`、`requires_marks`、`orientations`、`read_window` 和 `cover` 默认为空数组。空 `orientations` 允许任意候选背向。落墨须在该背向的指定印区内。标记条件按压前可见性判断，读窗使用压后可见性，遮挡跨步骤累积。读数三列依次为 x、y、标识，规范顺序为行、列、标识。齐备意味着各相容解释的指定印区都已印全。校样以固定版和已确认读数为依据，按真实可见结果判断能否走完。只有正式指令卡用于实作。

## 公开接口

网页使用表单编码。所有查询参数和表单字段都可从页面生成的链接及表单取得。

| 方法与路径 | 参数 | 正常结果 |
| --- | --- | --- |
| GET `/` | 可选 `draft` | 草稿编辑、固定版和开件入口 |
| POST `/edition` | `layout`、`operation` 为 `save` 或 `freeze` | 保存草稿或冻结修订 |
| POST `/open` | `edition`、`class`、`work` | 转到工作件当前进度 |
| GET `/progress` | `work` | 当前办理状态和原待办 |
| POST `/issue` | `work`、表单请求号 `request_id` | 转到正式指令或原办理结果 |
| GET `/observation` | `work`、`instruction` | 原指令或原回执 |
| POST `/observation` | `work`、`instruction`、`outcome`，实压时填写 `reading` | 原回执或可纠正的表单 |
| POST `/seal` | `work` | 转到冻结样件 |
| GET `/class` | `class` | 课次的已封样件，按封存顺序 |
| GET `/specimen` | `specimen` | 该号封存的版本和实压记录 |

`outcome` 取 `pressed` 或 `unpressed`。未知记录返回 404。输入及读数校验错误返回 422。同号冲突、当前无共同行动的领步请求、试压未齐备时的封样请求返回 409。查进度和原号回读是只读操作。已经成功处理的同一领步表单可在当前没有待办时复领其原回执。独立页面在有待办时共享本件原指令。

Python 调用入口见 `catalog.editions`、`session.opening`、`session.issuance`、`session.confirm`、`session.progress`、`archive.seal`、`archive.readback` 和 `archive.class_index`。用 `web.server.initialize_database` 初始化数据库文件，用 `storage.connect` 获得连接。写入入口拥有自己的事务。词义、版源与实压确认序由持久记录决定，表单请求号只用于识别网页重投。
