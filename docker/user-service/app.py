import base64
import hashlib
import html
import hmac
import json
import os
import secrets
import shutil
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

import psycopg2
import requests
from flask import Flask, jsonify, redirect, request


app = Flask(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:18080").rstrip("/")
WECOM_CORP_ID = os.getenv("WECOM_CORP_ID", "")
WECOM_AGENT_ID = os.getenv("WECOM_AGENT_ID", "")
WECOM_SECRET = os.getenv("WECOM_SECRET", "")
WECOM_REDIRECT_URI = os.getenv("WECOM_REDIRECT_URI", f"{APP_BASE_URL}/auth/callback")
WECOM_STATE_SECRET = os.getenv("WECOM_STATE_SECRET", "state-secret")
WECOM_MOCK_MODE = os.getenv("WECOM_MOCK_MODE", "false").lower() == "true"
WECOM_MOCK_USER_ID = os.getenv("WECOM_MOCK_USER_ID", "demo-user")
OPENCLAW_GATEWAY_WS_URL = os.getenv("OPENCLAW_GATEWAY_WS_URL", "ws://openclaw-gateway:18789")
ADMIN_BINDING_KEY = os.getenv("ADMIN_BINDING_KEY", os.getenv("OPENCLAW_GATEWAY_TOKEN", ""))
WORKSPACES_DIR = Path("/app/workspaces")
TEMPLATES_DIR = Path("/app/templates")
DEFAULT_TEMPLATE_DIR = TEMPLATES_DIR / "default"


def db_conn():
    return psycopg2.connect(DATABASE_URL)


def init_schema():
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id BIGSERIAL PRIMARY KEY,
                    user_id TEXT UNIQUE NOT NULL,
                    display_name TEXT,
                    auth_token TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS bots (
                    id BIGSERIAL PRIMARY KEY,
                    bot_id TEXT UNIQUE NOT NULL,
                    user_id TEXT NOT NULL REFERENCES users(user_id),
                    bot_name TEXT NOT NULL,
                    bot_token TEXT NOT NULL,
                    workspace_path TEXT NOT NULL,
                    gateway_ws_url TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_mappings (
                    id BIGSERIAL PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(user_id),
                    mode TEXT NOT NULL,
                    primary_bot_id TEXT NOT NULL,
                    secondary_bot_id TEXT NOT NULL,
                    wecom_user_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE(user_id, mode)
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS mode_b_bindings (
                    id BIGSERIAL PRIMARY KEY,
                    wecom_user_id TEXT UNIQUE NOT NULL,
                    bot_id TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    verify_source TEXT NOT NULL DEFAULT 'unknown',
                    verify_session_id TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS mode_b_binding_migration_issues (
                    id BIGSERIAL PRIMARY KEY,
                    wecom_user_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    primary_bot_id TEXT,
                    secondary_bot_id TEXT,
                    issue_reason TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS wecom_verify_sessions (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    source TEXT NOT NULL,
                    wecom_user_id TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    verified_at TIMESTAMPTZ
                );
                """
            )
            cur.execute(
                """
                INSERT INTO mode_b_binding_migration_issues(wecom_user_id, mode, primary_bot_id, secondary_bot_id, issue_reason)
                SELECT bm.user_id, bm.mode, bm.primary_bot_id, bm.secondary_bot_id, 'mode-b-dual-bot-not-supported'
                FROM bot_mappings bm
                WHERE bm.mode='B'
                  AND bm.secondary_bot_id IS NOT NULL
                  AND bm.secondary_bot_id <> ''
                  AND bm.secondary_bot_id <> bm.primary_bot_id
                  AND NOT EXISTS (
                      SELECT 1 FROM mode_b_binding_migration_issues i
                      WHERE i.wecom_user_id=bm.user_id
                        AND i.mode='B'
                        AND COALESCE(i.primary_bot_id,'')=COALESCE(bm.primary_bot_id,'')
                        AND COALESCE(i.secondary_bot_id,'')=COALESCE(bm.secondary_bot_id,'')
                  );
                """
            )
            cur.execute(
                """
                INSERT INTO mode_b_bindings(wecom_user_id, bot_id, status, verify_source, verify_session_id, updated_at)
                SELECT bm.user_id, bm.primary_bot_id, 'active', 'migration', NULL, NOW()
                FROM bot_mappings bm
                WHERE bm.mode='B'
                  AND bm.primary_bot_id IS NOT NULL
                  AND bm.primary_bot_id <> ''
                  AND (bm.secondary_bot_id IS NULL OR bm.secondary_bot_id='' OR bm.secondary_bot_id=bm.primary_bot_id)
                ON CONFLICT (wecom_user_id) DO NOTHING;
                """
            )
        conn.commit()


def to_safe_user_id(user_id: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in user_id)
    return safe[:64] or "user"


def sign_state(user_hint: str) -> str:
    payload = f"{user_hint}:{int(time.time())}:{secrets.token_hex(8)}"
    sig = hmac.new(WECOM_STATE_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    raw = f"{payload}:{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def verify_state(state: str) -> bool:
    try:
        raw = base64.urlsafe_b64decode(state + "=" * (-len(state) % 4)).decode()
    except Exception:
        return False
    parts = raw.split(":")
    if len(parts) != 4:
        return False
    payload = ":".join(parts[:-1])
    sig = parts[-1]
    expected = hmac.new(WECOM_STATE_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False
    ts = int(parts[1])
    return abs(int(time.time()) - ts) <= 1800


def fetch_wecom_access_token() -> str:
    resp = requests.get(
        "https://qyapi.weixin.qq.com/cgi-bin/gettoken",
        params={"corpid": WECOM_CORP_ID, "corpsecret": WECOM_SECRET},
        timeout=8,
    )
    data = resp.json()
    if data.get("errcode") != 0:
        raise RuntimeError(data.get("errmsg", "wecom token fetch failed"))
    return data["access_token"]


def fetch_wecom_user_id(code: str, access_token: str) -> str:
    resp = requests.get(
        "https://qyapi.weixin.qq.com/cgi-bin/auth/getuserinfo",
        params={"access_token": access_token, "code": code},
        timeout=8,
    )
    data = resp.json()
    if data.get("errcode") != 0:
        raise RuntimeError(data.get("errmsg", "wecom user fetch failed"))
    return data.get("UserId") or data.get("userid") or ""


def issue_auth_token(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users(user_id, display_name, auth_token, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT(user_id) DO UPDATE
                SET auth_token=EXCLUDED.auth_token, updated_at=NOW();
                """,
                (user_id, user_id, token),
            )
        conn.commit()
    return token


def get_user_id_by_token(token: str) -> str:
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE auth_token=%s;", (token,))
            row = cur.fetchone()
    return row[0] if row else ""


def ensure_workspace(user_id: str) -> Path:
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    user_workspace = WORKSPACES_DIR / to_safe_user_id(user_id)
    if not user_workspace.exists():
        shutil.copytree(DEFAULT_TEMPLATE_DIR, user_workspace)
    return user_workspace


def ws_to_health_url(ws_url: str) -> str:
    if ws_url.startswith("wss://"):
        return "https://" + ws_url[6:] + "/healthz"
    return "http://" + ws_url[5:] + "/healthz"


def append_query(url: str, params: dict[str, str]) -> str:
    parsed = urlparse(url)
    current = dict(parse_qsl(parsed.query, keep_blank_values=True))
    current.update({k: v for k, v in params.items() if v})
    new_query = urlencode(current)
    return urlunparse(parsed._replace(query=new_query))


def get_user_id_from_auth_header() -> str:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return ""
    user_token = auth.removeprefix("Bearer ").strip()
    return get_user_id_by_token(user_token)


def require_admin_key() -> bool:
    provided = request.headers.get("X-Admin-Key", "").strip()
    if not ADMIN_BINDING_KEY:
        return False
    return hmac.compare_digest(provided, ADMIN_BINDING_KEY)


def ensure_user(user_id: str) -> None:
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users(user_id, display_name, auth_token, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT(user_id) DO NOTHING;
                """,
                (user_id, user_id, secrets.token_urlsafe(24)),
            )
        conn.commit()


def callback_web_page(user_id: str, token: str) -> str:
    payload = json.dumps({"type": "oc-auth", "userId": user_id, "authToken": token}, ensure_ascii=False)
    fallback = "/auth/guide"
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>登录完成</title>
</head>
<body>
  <div style="font-family:Arial,sans-serif;padding:24px;">登录完成，正在返回引导页...</div>
  <script>
    const payload = {payload};
    if (window.opener && window.opener !== window) {{
      window.opener.postMessage(payload, window.location.origin);
      window.close();
    }} else {{
      const hash = "#userId=" + encodeURIComponent(payload.userId) + "&authToken=" + encodeURIComponent(payload.authToken);
      window.location.replace("{fallback}" + hash);
    }}
  </script>
</body>
</html>"""


def guide_page() -> str:
    safe_base = html.escape(APP_BASE_URL)
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>个人助理上线引导</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 0; background: #f5f7fb; color: #111827; }}
    .wrap {{ max-width: 1080px; margin: 0 auto; padding: 24px; }}
    .card {{ background: #fff; border-radius: 12px; padding: 18px; margin-bottom: 14px; box-shadow: 0 2px 10px rgba(0,0,0,.06); }}
    .row {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    button {{ border: 0; border-radius: 8px; background: #2563eb; color: #fff; padding: 10px 14px; cursor: pointer; }}
    select {{ border: 1px solid #d1d5db; border-radius: 8px; padding: 10px; min-width: 180px; }}
    input {{ border: 1px solid #d1d5db; border-radius: 8px; padding: 10px; min-width: 280px; }}
    .ok {{ color: #047857; }}
    .warn {{ color: #b45309; }}
    .mono {{ font-family: Consolas, monospace; word-break: break-all; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }}
    pre {{ background: #111827; color: #e5e7eb; border-radius: 8px; padding: 12px; overflow-x: auto; max-height: 360px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h2>个人助理上线引导</h2>
    <div class="card">
      <div>入口基址：<span class="mono">{safe_base}</span></div>
      <div id="secureHint" class="warn"></div>
    </div>
    <div class="card">
      <h3>步骤1：企业微信登录并获取 Token</h3>
      <div class="row">
        <button id="loginBtn">开始企业微信登录</button>
      </div>
      <div>用户ID：<span id="userId" class="mono">未获取</span></div>
      <div>AuthToken：<span id="authToken" class="mono">未获取</span></div>
    </div>
    <div class="card">
      <h3>步骤2：在企业微信后台创建并保存个人助理机器人</h3>
      <ul>
        <li>连接方式选择“使用长连接”</li>
        <li>可见范围建议仅当前用户本人</li>
        <li>填写机器人名称与简介后点击保存</li>
        <li>在 API 配置中复制 Bot ID 与 Secret</li>
      </ul>
    </div>
    <div class="card">
      <h3>步骤3：回填 BotID 与 Secret 并绑定</h3>
      <div class="row">
        <input id="botName" value="personal-assistant" placeholder="机器人名称" />
        <input id="botDescription" placeholder="机器人简介" />
        <input id="botIdInput" placeholder="从企业微信复制 Bot ID" />
        <input id="botSecretInput" type="password" placeholder="从企业微信复制 Secret" />
        <button id="bindBtn">绑定并验证凭据</button>
      </div>
      <div>BotID：<span id="botId" class="mono">未绑定</span></div>
      <div>工作区：<span id="workspacePath" class="mono">未绑定</span></div>
      <div>网关WS：<span id="gatewayWsUrl" class="mono">未绑定</span></div>
      <div>绑定结果：<span id="bindResult" class="mono">未执行</span></div>
    </div>
    <div class="card">
      <h3>步骤4：验证通道并完成个人助理配置</h3>
      <div class="row">
        <button id="verifyBtn">验证通道</button>
      </div>
      <div id="verifyResult" class="mono">未验证</div>
    </div>
    <div class="card">
      <h3>步骤5：表结构与数据字典展示</h3>
      <div class="row">
        <button id="loadSchemaBtn">加载表结构与数据字典</button>
      </div>
      <pre id="schemaResult">未加载</pre>
    </div>
    <div class="card">
      <h3>步骤6：映射管理（Channel=公司 / Teams=部门 / Agents=Bot）</h3>
      <div class="grid">
        <div>
          <div class="row">
            <select id="mappingMode">
              <option value="A">模式A</option>
            </select>
            <input id="primaryBotIdInput" placeholder="公司 Channel 对应 Bot ID" />
            <input id="secondaryBotIdInput" placeholder="部门 Teams 对应 Bot ID" />
            <button id="saveMappingBtn">保存映射</button>
            <button id="loadMappingsBtn">刷新映射</button>
          </div>
          <div>映射保存结果：<span id="mappingSaveResult" class="mono">未执行</span></div>
        </div>
        <div>
          <pre id="mappingListResult">未加载</pre>
        </div>
      </div>
    </div>
    <div class="card">
      <h3>步骤7：模式 A/B 绑定自检（返回企业微信ID）</h3>
      <div class="row">
        <select id="selfCheckMode">
          <option value="">全部模式</option>
          <option value="A">模式A</option>
          <option value="B">模式B</option>
        </select>
        <button id="selfCheckBtn">执行绑定自检</button>
      </div>
      <div>企业微信ID：<span id="wecomUserIdResult" class="mono">未获取</span></div>
      <pre id="selfCheckResult">未执行</pre>
    </div>
    <div class="card">
      <h3>步骤8：模式B 管理端全局管理</h3>
      <div class="row">
        <input id="adminKeyInput" type="password" placeholder="管理端 Admin Key" />
        <input id="localWecomUserIdInput" placeholder="本机企业微信UID（已登录可直接填）" />
        <button id="startVerifyBtn">获取企业微信ID</button>
        <button id="checkVerifyBtn">检查二维码登录结果</button>
      </div>
      <div class="row">
        <input id="adminTargetUserIdInput" placeholder="目标企业微信UID（如 zhangsan）" />
        <input id="adminBotIdInput" placeholder="Bot ID（模式B单Bot）" />
        <input id="adminBotSecretInput" type="password" placeholder="Bot Secret" />
        <button id="adminAutoBindBtn">管理端自动绑定</button>
        <button id="adminOverviewBtn">加载全局信息</button>
      </div>
      <div>验证会话：<span id="verifySessionResult" class="mono">未创建</span></div>
      <div>二维码登录地址：<span id="verifyQrUrlResult" class="mono">无</span></div>
      <div>管理绑定结果：<span id="adminBindResult" class="mono">未执行</span></div>
      <pre id="adminOverviewResult">未加载</pre>
    </div>
  </div>
  <script>
    let authToken = "";
    let userId = "";
    let botInfo = null;
    const secureHint = document.getElementById("secureHint");
    const isLocal = ["127.0.0.1", "localhost"].includes(window.location.hostname);
    if (!isLocal && window.location.protocol !== "https:") {{
      secureHint.textContent = "当前不是 HTTPS。线上部署请使用 HTTPS 域名，确保 OAuth 与 Token 链路安全。";
    }} else {{
      secureHint.textContent = "链路检查通过：本地或 HTTPS 环境。";
      secureHint.className = "ok";
    }}
    function renderAuth() {{
      document.getElementById("userId").textContent = userId || "未获取";
      document.getElementById("authToken").textContent = authToken || "未获取";
    }}
    function renderBot() {{
      document.getElementById("botId").textContent = botInfo?.botId || "未创建";
      document.getElementById("workspacePath").textContent = botInfo?.workspacePath || "未创建";
      document.getElementById("gatewayWsUrl").textContent = botInfo?.gatewayWsUrl || "未创建";
    }}
    function parseHash() {{
      const q = new URLSearchParams(window.location.hash.replace(/^#/, ""));
      const t = q.get("authToken");
      const u = q.get("userId");
      if (t) authToken = t;
      if (u) userId = u;
      renderAuth();
    }}
    window.addEventListener("message", (e) => {{
      if (e.origin !== window.location.origin) return;
      if (!e.data || e.data.type !== "oc-auth") return;
      authToken = e.data.authToken || "";
      userId = e.data.userId || "";
      renderAuth();
    }});
    document.getElementById("loginBtn").onclick = () => {{
      window.open("/auth/login?mode=web", "oc_wecom_login", "width=520,height=740");
    }};
    document.getElementById("bindBtn").onclick = async () => {{
      if (!authToken) {{
        alert("请先完成登录获取 authToken");
        return;
      }}
      const botName = document.getElementById("botName").value || "personal-assistant";
      const botDescription = document.getElementById("botDescription").value || "";
      const botId = document.getElementById("botIdInput").value || "";
      const botSecret = document.getElementById("botSecretInput").value || "";
      const resp = await fetch("/api/bind-wecom-bot", {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "Authorization": "Bearer " + authToken
        }},
        body: JSON.stringify({{ botName, botDescription, botId, botSecret }})
      }});
      const data = await resp.json();
      if (!resp.ok || !data.ok) {{
        alert("绑定失败：" + (data.error || resp.status));
        document.getElementById("bindResult").textContent = "失败";
        return;
      }}
      botInfo = data;
      renderBot();
      document.getElementById("bindResult").textContent = "成功";
    }};
    document.getElementById("verifyBtn").onclick = async () => {{
      if (!authToken) {{
        alert("请先完成登录获取 authToken");
        return;
      }}
      const resp = await fetch("/api/verify-bot-channel", {{
        method: "POST",
        headers: {{ "Authorization": "Bearer " + authToken }}
      }});
      const data = await resp.json();
      document.getElementById("verifyResult").textContent = JSON.stringify(data);
    }};
    document.getElementById("loadSchemaBtn").onclick = async () => {{
      const resp = await fetch("/api/schema-dictionary");
      const data = await resp.json();
      document.getElementById("schemaResult").textContent = JSON.stringify(data, null, 2);
    }};
    document.getElementById("saveMappingBtn").onclick = async () => {{
      if (!authToken) {{
        alert("请先完成登录获取 authToken");
        return;
      }}
      const mode = document.getElementById("mappingMode").value;
      const primaryBotId = document.getElementById("primaryBotIdInput").value || "";
      const secondaryBotId = document.getElementById("secondaryBotIdInput").value || "";
      const resp = await fetch("/api/bot-mappings", {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "Authorization": "Bearer " + authToken
        }},
        body: JSON.stringify({{ mode, primaryBotId, secondaryBotId }})
      }});
      const data = await resp.json();
      if (!resp.ok || !data.ok) {{
        document.getElementById("mappingSaveResult").textContent = "失败：" + (data.error || resp.status);
        return;
      }}
      document.getElementById("mappingSaveResult").textContent = "成功";
      document.getElementById("mappingListResult").textContent = JSON.stringify(data.mappingView || data, null, 2);
    }};
    document.getElementById("loadMappingsBtn").onclick = async () => {{
      if (!authToken) {{
        alert("请先完成登录获取 authToken");
        return;
      }}
      const resp = await fetch("/api/bot-mappings", {{
        headers: {{
          "Authorization": "Bearer " + authToken
        }}
      }});
      const data = await resp.json();
      document.getElementById("mappingListResult").textContent = JSON.stringify(data.mappingViews || data, null, 2);
    }};
    document.getElementById("selfCheckBtn").onclick = async () => {{
      if (!authToken) {{
        alert("请先完成登录获取 authToken");
        return;
      }}
      const mode = document.getElementById("selfCheckMode").value || "";
      const resp = await fetch("/api/binding-self-check", {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "Authorization": "Bearer " + authToken
        }},
        body: JSON.stringify({{ mode }})
      }});
      const data = await resp.json();
      document.getElementById("wecomUserIdResult").textContent = data.wecomUserId || "未获取";
      document.getElementById("selfCheckResult").textContent = JSON.stringify(data, null, 2);
    }};
    let verifySessionId = "";
    document.getElementById("startVerifyBtn").onclick = async () => {{
      const adminKey = document.getElementById("adminKeyInput").value || "";
      const localWecomUserId = document.getElementById("localWecomUserIdInput").value || "";
      const resp = await fetch("/api/admin/wecom-verify/start", {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "X-Admin-Key": adminKey
        }},
        body: JSON.stringify({{ localWecomUserId }})
      }});
      const data = await resp.json();
      if (!resp.ok || !data.ok) {{
        document.getElementById("verifySessionResult").textContent = "失败：" + (data.error || resp.status);
        return;
      }}
      verifySessionId = data.sessionId || "";
      document.getElementById("verifySessionResult").textContent = verifySessionId || "无";
      document.getElementById("verifyQrUrlResult").textContent = data.qrLoginUrl || "本机已验证";
      if (data.wecomUserId) {{
        document.getElementById("adminTargetUserIdInput").value = data.wecomUserId;
      }}
    }};
    document.getElementById("checkVerifyBtn").onclick = async () => {{
      const adminKey = document.getElementById("adminKeyInput").value || "";
      if (!verifySessionId) {{
        alert("请先获取企业微信ID，创建验证会话");
        return;
      }}
      const resp = await fetch("/api/admin/wecom-verify/result?sessionId=" + encodeURIComponent(verifySessionId), {{
        headers: {{
          "X-Admin-Key": adminKey
        }}
      }});
      const data = await resp.json();
      if (!resp.ok || !data.ok) {{
        document.getElementById("verifySessionResult").textContent = "失败：" + (data.error || resp.status);
        return;
      }}
      document.getElementById("verifySessionResult").textContent = (data.status || "") + " / " + verifySessionId;
      if (data.wecomUserId) {{
        document.getElementById("adminTargetUserIdInput").value = data.wecomUserId;
      }}
      if (data.qrLoginUrl) {{
        document.getElementById("verifyQrUrlResult").textContent = data.qrLoginUrl;
      }}
    }};
    document.getElementById("adminAutoBindBtn").onclick = async () => {{
      const adminKey = document.getElementById("adminKeyInput").value || "";
      const targetWecomUserId = document.getElementById("adminTargetUserIdInput").value || "";
      const botId = document.getElementById("adminBotIdInput").value || "";
      const botSecret = document.getElementById("adminBotSecretInput").value || "";
      const resp = await fetch("/api/admin/auto-bind", {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "X-Admin-Key": adminKey
        }},
        body: JSON.stringify({{ targetWecomUserId, botId, botSecret, verifySessionId }})
      }});
      const data = await resp.json();
      if (!resp.ok || !data.ok) {{
        document.getElementById("adminBindResult").textContent = "失败：" + (data.error || resp.status);
        return;
      }}
      document.getElementById("adminBindResult").textContent = "成功";
      document.getElementById("adminOverviewResult").textContent = JSON.stringify(data, null, 2);
    }};
    document.getElementById("adminOverviewBtn").onclick = async () => {{
      const adminKey = document.getElementById("adminKeyInput").value || "";
      const resp = await fetch("/api/admin/overview", {{
        headers: {{
          "X-Admin-Key": adminKey
        }}
      }});
      const data = await resp.json();
      document.getElementById("adminOverviewResult").textContent = JSON.stringify(data.adminView || data, null, 2);
    }};
    parseHash();
    renderAuth();
    renderBot();
  </script>
</body>
</html>"""


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True})


@app.get("/api/v1/ping")
def ping():
    return jsonify(
        {
            "service": "user-service",
            "status": "ok",
            "databaseUrlConfigured": bool(DATABASE_URL),
            "wecomMockMode": WECOM_MOCK_MODE,
        }
    )


@app.get("/auth/login")
def auth_login():
    mode = request.args.get("mode", "")
    state = sign_state("wecom")
    if WECOM_MOCK_MODE:
        mock_user_id = request.args.get("mock_user_id", WECOM_MOCK_USER_ID)
        callback_url = append_query(
            f"{APP_BASE_URL}/auth/callback",
            {"code": "mock-code", "state": state, "mock_user_id": mock_user_id, "mode": mode},
        )
        return redirect(callback_url, code=302)
    redirect_target = WECOM_REDIRECT_URI
    if mode == "web":
        redirect_target = append_query(WECOM_REDIRECT_URI, {"mode": "web"})
    redirect_uri = quote(redirect_target, safe="")
    oauth_url = (
        "https://open.weixin.qq.com/connect/oauth2/authorize"
        f"?appid={WECOM_CORP_ID}&redirect_uri={redirect_uri}&response_type=code"
        f"&scope=snsapi_base&agentid={WECOM_AGENT_ID}&state={state}#wechat_redirect"
    )
    return redirect(oauth_url, code=302)


@app.get("/auth/guide")
def auth_guide():
    return guide_page(), 200, {"Content-Type": "text/html; charset=utf-8"}


@app.get("/auth/callback")
def auth_callback():
    mode = request.args.get("mode", "")
    code = request.args.get("code", "")
    state = request.args.get("state", "")
    if not code or not verify_state(state):
        return jsonify({"ok": False, "error": "invalid oauth callback"}), 400
    if WECOM_MOCK_MODE:
        user_id = request.args.get("mock_user_id", WECOM_MOCK_USER_ID)
    else:
        access_token = fetch_wecom_access_token()
        user_id = fetch_wecom_user_id(code, access_token)
    if not user_id:
        return jsonify({"ok": False, "error": "failed to resolve user"}), 400
    token = issue_auth_token(user_id)
    if mode == "web":
        return callback_web_page(user_id, token), 200, {"Content-Type": "text/html; charset=utf-8"}
    return jsonify({"ok": True, "userId": user_id, "authToken": token})


@app.post("/api/bind-wecom-bot")
def bind_wecom_bot():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    payload = request.get_json(silent=True) or {}
    bot_id = str(payload.get("botId") or "").strip()
    bot_secret = str(payload.get("botSecret") or "").strip()
    bot_name = str(payload.get("botName") or "personal-assistant").strip() or "personal-assistant"
    bot_description = str(payload.get("botDescription") or "").strip()
    if not bot_id or not bot_secret:
        return jsonify({"ok": False, "error": "botId and botSecret are required"}), 400
    if len(bot_id) < 8 or len(bot_secret) < 8:
        return jsonify({"ok": False, "error": "botId or botSecret format invalid"}), 400
    workspace = ensure_workspace(user_id)
    full_name = bot_name if not bot_description else f"{bot_name} - {bot_description[:60]}"
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO bots(bot_id, user_id, bot_name, bot_token, workspace_path, gateway_ws_url)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (bot_id) DO UPDATE
                SET bot_name=EXCLUDED.bot_name,
                    bot_token=EXCLUDED.bot_token,
                    workspace_path=EXCLUDED.workspace_path,
                    gateway_ws_url=EXCLUDED.gateway_ws_url
                WHERE bots.user_id=EXCLUDED.user_id
                RETURNING bot_id;
                """,
                (bot_id, user_id, full_name, bot_secret, str(workspace), OPENCLAW_GATEWAY_WS_URL),
            )
            row = cur.fetchone()
        conn.commit()
    if not row:
        return jsonify({"ok": False, "error": "botId already bound by another user"}), 409
    return jsonify(
        {
            "ok": True,
            "userId": user_id,
            "botId": bot_id,
            "workspacePath": str(workspace),
            "gatewayWsUrl": OPENCLAW_GATEWAY_WS_URL,
            "secretConfigured": True,
        }
    )


@app.post("/api/create-bot")
def create_bot():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    payload = request.get_json(silent=True) or {}
    bot_name = str(payload.get("botName") or "personal-assistant").strip() or "personal-assistant"
    workspace = ensure_workspace(user_id)
    bot_id = f"bot-{uuid.uuid4().hex[:12]}"
    bot_token = secrets.token_urlsafe(24)
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO bots(bot_id, user_id, bot_name, bot_token, workspace_path, gateway_ws_url)
                VALUES (%s, %s, %s, %s, %s, %s);
                """,
                (bot_id, user_id, bot_name, bot_token, str(workspace), OPENCLAW_GATEWAY_WS_URL),
            )
        conn.commit()
    return jsonify(
        {
            "ok": True,
            "userId": user_id,
            "botId": bot_id,
            "botToken": bot_token,
            "workspacePath": str(workspace),
            "gatewayWsUrl": OPENCLAW_GATEWAY_WS_URL,
        }
    )


@app.post("/api/verify-bot-channel")
def verify_bot_channel():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    health_url = ws_to_health_url(OPENCLAW_GATEWAY_WS_URL)
    resp = requests.get(health_url, timeout=5)
    return jsonify({"ok": resp.ok, "statusCode": resp.status_code, "userId": user_id})


@app.get("/api/bots")
def list_bots():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT bot_id, bot_name, workspace_path, created_at FROM bots WHERE user_id=%s ORDER BY created_at DESC;",
                (user_id,),
            )
            rows = cur.fetchall()
    bots = [
        {"botId": row[0], "botName": row[1], "workspacePath": row[2], "createdAt": row[3].isoformat()}
        for row in rows
    ]
    return jsonify({"ok": True, "userId": user_id, "bots": bots})


@app.get("/api/schema-dictionary")
def schema_dictionary():
    tables = ("users", "bots", "bot_mappings", "mode_b_bindings", "mode_b_binding_migration_issues", "wecom_verify_sessions")
    dictionary = {
        "users": {
            "id": "用户记录主键",
            "user_id": "企业微信用户ID",
            "display_name": "展示名称",
            "auth_token": "登录授权令牌",
            "created_at": "创建时间",
            "updated_at": "更新时间",
        },
        "bots": {
            "id": "机器人记录主键",
            "bot_id": "企业微信Bot ID",
            "user_id": "归属企业微信用户ID",
            "bot_name": "机器人名称",
            "bot_token": "机器人Secret",
            "workspace_path": "工作区路径",
            "gateway_ws_url": "代理WS地址",
            "created_at": "创建时间",
        },
        "bot_mappings": {
            "id": "映射记录主键",
            "user_id": "归属企业微信用户ID",
            "mode": "映射模式（A/B）",
            "primary_bot_id": "公司 Channel 对应 Bot ID",
            "secondary_bot_id": "部门 Teams 对应 Bot ID",
            "wecom_user_id": "企业微信ID",
            "status": "映射状态",
            "created_at": "创建时间",
            "updated_at": "更新时间",
        },
        "mode_b_bindings": {
            "id": "模式B绑定主键",
            "wecom_user_id": "企业微信UID主键",
            "bot_id": "模式B唯一Bot ID",
            "status": "绑定状态",
            "verify_source": "验证来源（local/qr/migration）",
            "verify_session_id": "验证会话ID",
            "created_at": "创建时间",
            "updated_at": "更新时间",
        },
        "mode_b_binding_migration_issues": {
            "id": "迁移异常主键",
            "wecom_user_id": "企业微信UID",
            "mode": "来源模式",
            "primary_bot_id": "原主Bot ID",
            "secondary_bot_id": "原辅Bot ID",
            "issue_reason": "异常原因",
            "created_at": "创建时间",
        },
        "wecom_verify_sessions": {
            "id": "验证会话ID",
            "status": "状态（pending/verified）",
            "source": "来源（local/qr）",
            "wecom_user_id": "企业微信UID",
            "created_at": "创建时间",
            "verified_at": "验证完成时间",
        },
    }
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name, column_name, data_type, is_nullable, ordinal_position
                FROM information_schema.columns
                WHERE table_schema='public' AND table_name = ANY(%s)
                ORDER BY table_name, ordinal_position;
                """,
                (list(tables),),
            )
            rows = cur.fetchall()
    grouped: dict[str, list[dict[str, str]]] = {name: [] for name in tables}
    for row in rows:
        table_name, column_name, data_type, is_nullable, ordinal_position = row
        grouped.setdefault(table_name, []).append(
            {
                "columnName": column_name,
                "dataType": data_type,
                "nullable": is_nullable == "YES",
                "ordinalPosition": ordinal_position,
                "description": dictionary.get(table_name, {}).get(column_name, ""),
            }
        )
    result = [{"tableName": table, "columns": grouped.get(table, [])} for table in tables]
    return jsonify({"ok": True, "tables": result})


@app.get("/api/bot-mappings")
def list_bot_mappings():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT mode, primary_bot_id, secondary_bot_id, wecom_user_id, status, updated_at
                FROM bot_mappings
                WHERE user_id=%s
                ORDER BY mode ASC;
                """,
                (user_id,),
            )
            rows = cur.fetchall()
    mappings = []
    mapping_views = []
    for row in rows:
        item = {
            "mode": row[0],
            "primaryBotId": row[1],
            "secondaryBotId": row[2],
            "wecomUserId": row[3],
            "status": row[4],
            "updatedAt": row[5].isoformat(),
        }
        mappings.append(item)
        mapping_views.append(
            {
                "mode": row[0],
                "channelCompanyBotId": row[1],
                "teamsDepartmentBotId": row[2],
                "agentsBotIds": [row[1], row[2]],
                "wecomUserId": row[3],
                "status": row[4],
                "updatedAt": row[5].isoformat(),
            }
        )
    return jsonify({"ok": True, "userId": user_id, "mappings": mappings, "mappingViews": mapping_views})


@app.post("/api/bot-mappings")
def save_bot_mapping():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode") or "").strip().upper()
    primary_bot_id = str(payload.get("primaryBotId") or "").strip()
    secondary_bot_id = str(payload.get("secondaryBotId") or "").strip()
    if mode != "A":
        return jsonify({"ok": False, "error": "only mode A supports channel/teams dual-bot mapping"}), 400
    if not primary_bot_id or not secondary_bot_id:
        return jsonify({"ok": False, "error": "primaryBotId and secondaryBotId are required"}), 400
    if primary_bot_id == secondary_bot_id:
        return jsonify({"ok": False, "error": "primary and secondary bot must be different"}), 400
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT bot_id FROM bots WHERE user_id=%s AND bot_id IN (%s, %s);",
                (user_id, primary_bot_id, secondary_bot_id),
            )
            bot_rows = cur.fetchall()
            if len(bot_rows) != 2:
                return jsonify({"ok": False, "error": "bots must be bound by current user first"}), 400
            cur.execute(
                """
                INSERT INTO bot_mappings(user_id, mode, primary_bot_id, secondary_bot_id, wecom_user_id, status, updated_at)
                VALUES (%s, %s, %s, %s, %s, 'active', NOW())
                ON CONFLICT(user_id, mode) DO UPDATE
                SET primary_bot_id=EXCLUDED.primary_bot_id,
                    secondary_bot_id=EXCLUDED.secondary_bot_id,
                    wecom_user_id=EXCLUDED.wecom_user_id,
                    status='active',
                    updated_at=NOW()
                RETURNING mode, primary_bot_id, secondary_bot_id, wecom_user_id, status, updated_at;
                """,
                (user_id, mode, primary_bot_id, secondary_bot_id, user_id),
            )
            row = cur.fetchone()
        conn.commit()
    mapping = {
        "mode": row[0],
        "primaryBotId": row[1],
        "secondaryBotId": row[2],
        "wecomUserId": row[3],
        "status": row[4],
        "updatedAt": row[5].isoformat(),
    }
    mapping_view = {
        "mode": row[0],
        "channelCompanyBotId": row[1],
        "teamsDepartmentBotId": row[2],
        "agentsBotIds": [row[1], row[2]],
        "wecomUserId": row[3],
        "status": row[4],
        "updatedAt": row[5].isoformat(),
    }
    return jsonify({"ok": True, "userId": user_id, "mapping": mapping, "mappingView": mapping_view})


@app.post("/api/binding-self-check")
def binding_self_check():
    user_id = get_user_id_from_auth_header()
    if not user_id:
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode") or "").strip().upper()
    modes = ["A", "B"] if not mode else [mode]
    if mode and mode not in ("A", "B"):
        return jsonify({"ok": False, "error": "mode must be A or B"}), 400
    health_url = ws_to_health_url(OPENCLAW_GATEWAY_WS_URL)
    gateway_ok = False
    status_code = 0
    try:
        resp = requests.get(health_url, timeout=5)
        gateway_ok = resp.ok
        status_code = resp.status_code
    except Exception:
        gateway_ok = False
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT mode, primary_bot_id, secondary_bot_id, status, updated_at
                FROM bot_mappings
                WHERE user_id=%s AND mode='A'
                ORDER BY mode ASC;
                """,
                (user_id,),
            )
            a_rows = cur.fetchall()
            cur.execute(
                """
                SELECT wecom_user_id, bot_id, status, updated_at
                FROM mode_b_bindings
                WHERE wecom_user_id=%s;
                """,
                (user_id,),
            )
            b_row = cur.fetchone()
    mapping_by_mode = {row[0]: row for row in a_rows}
    checks = []
    for each_mode in modes:
        if each_mode == "A":
            row = mapping_by_mode.get("A")
            checks.append(
                {
                    "mode": "A",
                    "bound": bool(row),
                    "channelCompanyBotId": row[1] if row else "",
                    "teamsDepartmentBotId": row[2] if row else "",
                    "status": row[3] if row else "missing",
                    "updatedAt": row[4].isoformat() if row else "",
                }
            )
        else:
            checks.append(
                {
                    "mode": "B",
                    "bound": bool(b_row),
                    "botId": b_row[1] if b_row else "",
                    "status": b_row[2] if b_row else "missing",
                    "updatedAt": b_row[3].isoformat() if b_row else "",
                }
            )
    ready = gateway_ok and all(item["bound"] for item in checks)
    return jsonify(
        {
            "ok": ready,
            "ready": ready,
            "wecomUserId": user_id,
            "gatewayReachable": gateway_ok,
            "gatewayStatusCode": status_code,
            "checks": checks,
        }
    )


@app.post("/api/admin/wecom-verify/start")
def admin_wecom_verify_start():
    if not require_admin_key():
        return jsonify({"ok": False, "error": "admin key invalid"}), 403
    payload = request.get_json(silent=True) or {}
    local_wecom_user_id = str(payload.get("localWecomUserId") or "").strip()
    session_id = uuid.uuid4().hex
    if local_wecom_user_id:
        with db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO wecom_verify_sessions(id, status, source, wecom_user_id, created_at, verified_at)
                    VALUES (%s, 'verified', 'local', %s, NOW(), NOW());
                    """,
                    (session_id, local_wecom_user_id),
                )
            conn.commit()
        return jsonify({"ok": True, "sessionId": session_id, "status": "verified", "wecomUserId": local_wecom_user_id})
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO wecom_verify_sessions(id, status, source, created_at)
                VALUES (%s, 'pending', 'qr', NOW());
                """,
                (session_id,),
            )
        conn.commit()
    qr_url = f"{APP_BASE_URL}/auth/wecom-qr?sessionId={session_id}"
    return jsonify({"ok": True, "sessionId": session_id, "status": "pending", "qrLoginUrl": qr_url})


@app.get("/api/admin/wecom-verify/result")
def admin_wecom_verify_result():
    if not require_admin_key():
        return jsonify({"ok": False, "error": "admin key invalid"}), 403
    session_id = request.args.get("sessionId", "").strip()
    if not session_id:
        return jsonify({"ok": False, "error": "sessionId is required"}), 400
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status, source, wecom_user_id, created_at, verified_at FROM wecom_verify_sessions WHERE id=%s;",
                (session_id,),
            )
            row = cur.fetchone()
    if not row:
        return jsonify({"ok": False, "error": "session not found"}), 404
    qr_url = f"{APP_BASE_URL}/auth/wecom-qr?sessionId={session_id}" if row[0] != "verified" else ""
    return jsonify(
        {
            "ok": True,
            "sessionId": session_id,
            "status": row[0],
            "source": row[1],
            "wecomUserId": row[2] or "",
            "createdAt": row[3].isoformat(),
            "verifiedAt": row[4].isoformat() if row[4] else "",
            "qrLoginUrl": qr_url,
        }
    )


@app.get("/auth/wecom-qr")
def auth_wecom_qr():
    session_id = request.args.get("sessionId", "").strip()
    if not session_id:
        return "missing sessionId", 400
    page = f"""<!doctype html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>企业微信扫码验证</title></head>
<body style="font-family:Arial,sans-serif;padding:24px;">
  <h3>企业微信二维码登录验证</h3>
  <p>请在扫码后输入企业微信UID完成验证回填。</p>
  <div style="display:flex;gap:8px;flex-wrap:wrap;">
    <input id="uid" placeholder="企业微信UID" style="padding:8px;min-width:280px;" />
    <button id="submit" style="padding:8px 12px;">提交验证</button>
  </div>
  <pre id="result" style="margin-top:12px;background:#111827;color:#e5e7eb;padding:12px;border-radius:8px;">未提交</pre>
  <script>
    document.getElementById("submit").onclick = async () => {{
      const wecomUserId = document.getElementById("uid").value || "";
      const resp = await fetch("/api/admin/wecom-verify/confirm", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{ sessionId: "{session_id}", wecomUserId }})
      }});
      const data = await resp.json();
      document.getElementById("result").textContent = JSON.stringify(data, null, 2);
    }};
  </script>
</body>
</html>"""
    return page, 200, {"Content-Type": "text/html; charset=utf-8"}


@app.post("/api/admin/wecom-verify/confirm")
def admin_wecom_verify_confirm():
    payload = request.get_json(silent=True) or {}
    session_id = str(payload.get("sessionId") or "").strip()
    wecom_user_id = str(payload.get("wecomUserId") or "").strip()
    if not session_id or not wecom_user_id:
        return jsonify({"ok": False, "error": "sessionId and wecomUserId are required"}), 400
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE wecom_verify_sessions
                SET status='verified', wecom_user_id=%s, verified_at=NOW()
                WHERE id=%s AND status='pending'
                RETURNING id;
                """,
                (wecom_user_id, session_id),
            )
            row = cur.fetchone()
        conn.commit()
    if not row:
        return jsonify({"ok": False, "error": "session is not pending or not found"}), 400
    return jsonify({"ok": True, "sessionId": session_id, "wecomUserId": wecom_user_id, "status": "verified"})


@app.get("/api/admin/overview")
def admin_overview():
    if not require_admin_key():
        return jsonify({"ok": False, "error": "admin key invalid"}), 403
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id, display_name, updated_at FROM users ORDER BY updated_at DESC LIMIT 200;")
            user_rows = cur.fetchall()
            cur.execute(
                """
                SELECT user_id, bot_id, bot_name, workspace_path, gateway_ws_url, created_at
                FROM bots ORDER BY created_at DESC LIMIT 400;
                """
            )
            bot_rows = cur.fetchall()
            cur.execute(
                """
                SELECT user_id, mode, primary_bot_id, secondary_bot_id, wecom_user_id, status, updated_at
                FROM bot_mappings ORDER BY updated_at DESC LIMIT 400;
                """
            )
            mapping_rows = cur.fetchall()
            cur.execute(
                """
                SELECT wecom_user_id, bot_id, status, verify_source, verify_session_id, updated_at
                FROM mode_b_bindings ORDER BY updated_at DESC LIMIT 400;
                """
            )
            mode_b_rows = cur.fetchall()
            cur.execute(
                """
                SELECT id, status, source, wecom_user_id, created_at, verified_at
                FROM wecom_verify_sessions ORDER BY created_at DESC LIMIT 200;
                """
            )
            verify_rows = cur.fetchall()
    users = [
        {"wecomUserId": row[0], "displayName": row[1], "updatedAt": row[2].isoformat()}
        for row in user_rows
    ]
    bots = [
        {
            "wecomUserId": row[0],
            "botId": row[1],
            "botName": row[2],
            "workspacePath": row[3],
            "gatewayWsUrl": row[4],
            "createdAt": row[5].isoformat(),
        }
        for row in bot_rows
    ]
    mappings = [
        {
            "wecomUserId": row[0],
            "mode": row[1],
            "primaryBotId": row[2],
            "secondaryBotId": row[3],
            "mappingWecomUserId": row[4],
            "status": row[5],
            "updatedAt": row[6].isoformat(),
        }
        for row in mapping_rows
    ]
    mapping_views = [
        {
            "wecomUserId": row[0],
            "mode": row[1],
            "channelCompanyBotId": row[2],
            "teamsDepartmentBotId": row[3],
            "agentsBotIds": [row[2], row[3]],
            "status": row[5],
            "updatedAt": row[6].isoformat(),
        }
        for row in mapping_rows
    ]
    mode_b_bindings = [
        {
            "wecomUserId": row[0],
            "botId": row[1],
            "status": row[2],
            "verifySource": row[3],
            "verifySessionId": row[4] or "",
            "updatedAt": row[5].isoformat(),
        }
        for row in mode_b_rows
    ]
    verify_sessions = [
        {
            "sessionId": row[0],
            "status": row[1],
            "source": row[2],
            "wecomUserId": row[3] or "",
            "createdAt": row[4].isoformat(),
            "verifiedAt": row[5].isoformat() if row[5] else "",
        }
        for row in verify_rows
    ]
    admin_view = {
        "summary": {
            "users": len(users),
            "bots": len(bots),
            "modeAMappings": len(mapping_views),
            "modeBBindings": len(mode_b_bindings),
            "verifySessions": len(verify_sessions),
        },
        "users": users,
        "agentsBots": bots,
        "channelTeamMappingsModeA": mapping_views,
        "singleBotBindingsModeB": mode_b_bindings,
        "uidVerifySessions": verify_sessions,
    }
    return jsonify(
        {
            "ok": True,
            "summary": {
                "users": len(users),
                "bots": len(bots),
                "mappings": len(mappings),
                "modeBBindings": len(mode_b_bindings),
            },
            "users": users,
            "bots": bots,
            "mappings": mappings,
            "mappingViews": mapping_views,
            "modeBBindings": mode_b_bindings,
            "verifySessions": verify_sessions,
            "adminView": admin_view,
        }
    )


@app.post("/api/admin/auto-bind")
def admin_auto_bind():
    if not require_admin_key():
        return jsonify({"ok": False, "error": "admin key invalid"}), 403
    payload = request.get_json(silent=True) or {}
    target_wecom_user_id = str(payload.get("targetWecomUserId") or "").strip()
    bot_id = str(payload.get("botId") or "").strip()
    bot_secret = str(payload.get("botSecret") or "").strip()
    verify_session_id = str(payload.get("verifySessionId") or "").strip()
    if not target_wecom_user_id:
        return jsonify({"ok": False, "error": "targetWecomUserId is required"}), 400
    if not bot_id or not bot_secret:
        return jsonify({"ok": False, "error": "botId and botSecret are required"}), 400
    if len(bot_id) < 8 or len(bot_secret) < 8:
        return jsonify({"ok": False, "error": "botId or botSecret format invalid"}), 400
    if not verify_session_id:
        return jsonify({"ok": False, "error": "verifySessionId is required"}), 400
    ensure_user(target_wecom_user_id)
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT status, wecom_user_id FROM wecom_verify_sessions
                WHERE id=%s;
                """,
                (verify_session_id,),
            )
            verify_row = cur.fetchone()
            if not verify_row or verify_row[0] != "verified":
                return jsonify({"ok": False, "error": "verifySessionId is not verified"}), 400
            if verify_row[1] != target_wecom_user_id:
                return jsonify({"ok": False, "error": "verifySessionId user mismatch"}), 400
            cur.execute("SELECT user_id FROM bots WHERE bot_id=%s;", (bot_id,))
            existing_bot = cur.fetchone()
            if existing_bot and existing_bot[0] != target_wecom_user_id:
                return jsonify({"ok": False, "error": "botId already bound by another user"}), 409
            workspace = ensure_workspace(target_wecom_user_id)
            cur.execute(
                """
                INSERT INTO bots(bot_id, user_id, bot_name, bot_token, workspace_path, gateway_ws_url)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (bot_id) DO UPDATE
                SET user_id=EXCLUDED.user_id,
                    bot_name=EXCLUDED.bot_name,
                    bot_token=EXCLUDED.bot_token,
                    workspace_path=EXCLUDED.workspace_path,
                    gateway_ws_url=EXCLUDED.gateway_ws_url
                WHERE bots.user_id=EXCLUDED.user_id
                RETURNING bot_id;
                """,
                (
                    bot_id,
                    target_wecom_user_id,
                    f"modeB-{target_wecom_user_id}",
                    bot_secret,
                    str(workspace),
                    OPENCLAW_GATEWAY_WS_URL,
                ),
            )
            bot_upsert = cur.fetchone()
            if not bot_upsert:
                return jsonify({"ok": False, "error": "botId already bound by another user"}), 409
            cur.execute(
                """
                INSERT INTO mode_b_bindings(wecom_user_id, bot_id, status, verify_source, verify_session_id, updated_at)
                VALUES (%s, %s, 'active', 'admin-auto-bind', %s, NOW())
                ON CONFLICT(wecom_user_id) DO UPDATE
                SET bot_id=EXCLUDED.bot_id,
                    status='active',
                    verify_source=EXCLUDED.verify_source,
                    verify_session_id=EXCLUDED.verify_session_id,
                    updated_at=NOW()
                RETURNING wecom_user_id, bot_id, status, verify_source, verify_session_id, updated_at;
                """,
                (target_wecom_user_id, bot_id, verify_session_id),
            )
            row = cur.fetchone()
        conn.commit()
    return jsonify(
        {
            "ok": True,
            "targetWecomUserId": target_wecom_user_id,
            "binding": {
                "mode": "B",
                "wecomUserId": row[0],
                "botId": row[1],
                "status": row[2],
                "verifySource": row[3],
                "verifySessionId": row[4] or "",
                "updatedAt": row[5].isoformat(),
            },
            "result": "bound",
        }
    )


if __name__ == "__main__":
    init_schema()
    port = int(os.getenv("USER_SERVICE_PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
