# 依赖来源与许可证

最后核对：2026-12-29，版本取自本机 `.venv` 的 `pip freeze` 与 `frontend/node_modules/*/package.json`。

## 原创部分

业务题面、初始 v1 代码、参考实现、替代实现、规避实现、verifier、E2E 脚本、10 张截图与文档为原创。业务数据全部虚构。授权见 `RIGHTS.md` 与 `LICENSE`。

## Python 依赖

| 依赖 | 固定版本 | 许可证 | 上游 |
|---|---:|---|---|
| FastAPI | 0.115.14 | MIT | https://github.com/fastapi/fastapi |
| Starlette | 0.46.2 | BSD-3-Clause | https://github.com/encode/starlette |
| Pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| SQLAlchemy | 2.0.41 | MIT | https://github.com/sqlalchemy/sqlalchemy |
| Uvicorn | 0.35.0 | BSD-3-Clause | https://github.com/encode/uvicorn |
| HTTPX | 0.28.1 | BSD-3-Clause | https://github.com/encode/httpx |
| pytest | 8.4.1 | MIT | https://github.com/pytest-dev/pytest |
| tzdata | 2025.2 | Apache-2.0 | https://github.com/python/tzdata |
| AnyIO | 4.16.0 | MIT | https://github.com/agronholm/anyio |

运行用第三方包由 `backend/requirements.txt` 固定；本机完整解析结果在 `evidence/versions.txt`。

## Node / 浏览器依赖

| 依赖 | 固定版本 | 许可证 | 上游 |
|---|---:|---|---|
| React / React DOM | 18.3.1 / 18.3.1 | MIT | https://github.com/facebook/react |
| Vite | 5.4.14 | MIT | https://github.com/vitejs/vite |
| @vitejs/plugin-react | 4.3.4 | MIT | https://github.com/vitejs/vite-plugin-react |
| TypeScript | 5.7.2 | Apache-2.0 | https://github.com/microsoft/TypeScript |
| Vitest | 2.1.9 | MIT | https://github.com/vitest-dev/vitest |
| jsdom | 25.0.1 | MIT | https://github.com/jsdom/jsdom |
| @testing-library/react | 16.1.0 | MIT | https://github.com/testing-library/react-testing-library |
| @testing-library/jest-dom | 6.6.3 | MIT | https://github.com/testing-library/jest-dom |
| @testing-library/user-event | 14.5.2 | MIT | https://github.com/testing-library/user-event |
| playwright-core | 1.51.1 | Apache-2.0 | https://github.com/microsoft/playwright |
| @types/node / @types/react / @types/react-dom | 22.10.2 / 18.3.12 / 18.3.1 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |

前端所有直接依赖锁定在 `frontend/package.json`，完整传递依赖锁定在 `frontend/package-lock.json`。安装后的每个包都保留自身 LICENSE；仓库不包含 `node_modules`。E2E 使用本机 Microsoft Edge 159.0.4402.78，仅用于截图与浏览器断言。

## 数据与素材

- 截图：`evidence/screenshots/*.png`，由 `verifier/e2e/e2e.mjs` 对本项目参考实现实时生成，非外部图片素材。
- 种子数据：`backend/app/db.py` 中 6 位会员、6 个充电桩的名称与费率为本题设计值。
- 无外部语料、客户文件、真实个人信息或付费素材。
