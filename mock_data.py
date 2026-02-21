import json

MOCK_PROJECTS = [
    # --- 7 dự án hợp lệ ---
    {
        "id": "10001",
        "spend": 15000,
        "revenue": 42000,
        "last_updated": "01/15/26",
        "objective": "Web",
    },
    {
        "id": "10002",
        "spend": 8500,
        "revenue": 21300,
        "last_updated": "02/03/26",
        "objective": "Search",
    },
    {
        "id": "10003",
        "spend": 0,
        "revenue": 0,
        "last_updated": "12/01/25",
        "objective": "Mess",
    },
    {
        "id": "10004",
        "spend": 32000,
        "revenue": 89500,
        "last_updated": "01/28/26",
        "objective": "Search",
    },
    {
        "id": "10005",
        "spend": 4700,
        "revenue": 11200,
        "last_updated": "11/20/25",
        "objective": "Web",
    },
    {
        "id": "10006",
        "spend": 61000,
        "revenue": 145000,
        "last_updated": "02/10/26",
        "objective": "Mess",
    },
    {
        "id": "10007",
        "spend": 0,
        "revenue": 0,
        "last_updated": "09/05/25",
        "objective": "Search",
    },

    # --- 3 dự án cố tình sai logic (dùng cho Audit) ---

    # Lỗi 1: Spend > 0 nhưng Revenue = 0
    {
        "id": "20001",
        "spend": 27000,
        "revenue": 0,          # BUG: có chi phí nhưng không có doanh thu
        "last_updated": "02/05/26",
        "objective": "Web",
    },

    # Lỗi 2: last_updated là ngày trong tương lai (so với 2026)
    {
        "id": "20002",
        "spend": 9800,
        "revenue": 24500,
        "last_updated": "11/30/27",   # BUG: ngày thuộc năm 2027
        "objective": "Mess",
    },

    # Lỗi 3: Spend âm
    {
        "id": "20003",
        "spend": -5000,        # BUG: chi phí không thể âm
        "revenue": 13000,
        "last_updated": "01/22/26",
        "objective": "Search",
    },
]

if __name__ == "__main__":
    print(json.dumps(MOCK_PROJECTS, indent=4, ensure_ascii=False))
