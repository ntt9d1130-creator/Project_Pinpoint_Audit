# 📌 Pinpoint Audit — Project Dashboard Auditor

> MVP 0.5 — Audit & quản trị dự án digital marketing từ Google Sheets.

![Python](https://img.shields.io/badge/Python-3.9+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.128-009688?logo=fastapi)
![License](https://img.shields.io/badge/License-MIT-green)

## 🎯 Tổng quan

Pinpoint Audit là web app giúp:
- **Sync data** từ nhiều Google Sheets (Plan vs Actual)
- **Audit tự động** dashboard dự án theo 5 tiêu chí chấm điểm
- **Phân tích** hiệu suất, so sánh KPIs, xếp hạng dự án
- **Gửi báo cáo** qua Google Chat webhook
- **Quản lý nhiều sheets** — scale lên hàng trăm dự án

## 📸 Screenshots

| Overview | Sheet Management | Audit Results |
|----------|-----------------|---------------|
| Dashboard tổng hợp với biểu đồ Plan vs Actual | Thêm/xóa/sync nhiều Google Sheets | Chấm điểm 5 tiêu chí cho từng dự án |

## 🚀 Cài đặt & Chạy

### 1. Clone repo
```bash
git clone https://github.com/YOUR_USERNAME/Project_Pinpoint_Audit.git
cd Project_Pinpoint_Audit
```

### 2. Cài dependencies
```bash
pip3 install -r backend/requirements.txt
```

### 3. Config environment
```bash
cp .env.example .env
# Sửa .env nếu cần (Google Sheets ID, webhook URL)
```

### 4. Chạy server
```bash
python3 -m backend.main
```

Mở browser → **http://localhost:8000**

## 📁 Cấu trúc

```
Project_Pinpoint_Audit/
├── backend/
│   ├── main.py              # FastAPI server (REST API)
│   ├── database.py          # SQLite + sheet registry CRUD
│   ├── models.py            # Pydantic models
│   ├── sheets_connector.py  # Google Sheets CSV connector
│   ├── audit_engine.py      # 5-rule scoring engine
│   ├── analysis.py          # Plan vs Actual analysis
│   ├── google_chat.py       # Google Chat webhook
│   ├── mcp_server.py        # MCP Server (AI integration)
│   └── requirements.txt
├── frontend/
│   ├── index.html           # Single-page dashboard
│   ├── styles.css           # Dark theme + glassmorphism
│   └── app.js               # Frontend logic
├── .env.example
├── .gitignore
└── README.md
```

## 🔧 API Endpoints

| Method | Endpoint | Mô tả |
|--------|----------|--------|
| `GET` | `/api/sheets` | Danh sách sheets đã đăng ký |
| `POST` | `/api/sheets` | Thêm Google Sheet mới |
| `DELETE` | `/api/sheets/{id}` | Xóa sheet + data |
| `POST` | `/api/sheets/sync` | Sync 1 sheet |
| `POST` | `/api/sheets/sync-all` | Sync tất cả sheets |
| `GET` | `/api/projects` | Danh sách dự án |
| `GET` | `/api/projects/{code}` | Chi tiết dự án |
| `POST` | `/api/audit/run` | Chạy audit toàn bộ |
| `GET` | `/api/audit/results` | Kết quả audit |
| `GET` | `/api/analysis/overview` | Phân tích tổng quan |
| `POST` | `/api/chat/send` | Gửi báo cáo qua Google Chat |

## 🛡️ Audit Rules (5 tiêu chí)

1. **Data Completeness** — Có đủ data Plan & Actual?
2. **Spend Tracking** — Actual spend có close với Plan?
3. **Funnel Metrics** — Có tracking impression/click/session?
4. **Revenue Attribution** — Có ghi nhận revenue?
5. **Dashboard Freshness** — Data có được cập nhật gần đây?

## 🤖 MCP Server (AI Integration)

```bash
python3 -m backend.mcp_server
```

Kết nối với Claude Desktop hoặc Cursor để query dự án bằng AI.

## 📋 Roadmap

- [x] MVP 0.5 — Core audit + multi-sheet management
- [ ] v1.0 — User authentication + role-based access
- [ ] v1.1 — Scheduled auto-sync (cron)
- [ ] v1.2 — Custom audit rules editor
- [ ] v2.0 — Multi-tenant SaaS deployment

## 📄 License

MIT License — Tùy ý sử dụng và chỉnh sửa.
