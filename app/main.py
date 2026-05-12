import csv
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

import webview

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
DATA_FILE = DATA_DIR / "records.json"
PLANS_FILE = DATA_DIR / "plans.json"
SUPPORTED_PLATFORMS = ["小红书", "抖音", "视频号"]


@dataclass
class AppConfig:
    reminder_poll_seconds: int = 30


class Repository:
    def __init__(self, path: Path, default: Any):
        self.path = path
        self.default = default
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save(default)

    def load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return self.default

    def save(self, data):
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class Api:
    def __init__(self, config: AppConfig):
        self.config = config
        self.records_repo = Repository(DATA_FILE, [])
        self.plans_repo = Repository(PLANS_FILE, [])
        self.notified_plan_ids = set()

    def _safe_int(self, value: Any) -> int:
        try:
            return int(float(str(value).strip()))
        except (TypeError, ValueError):
            return 0

    def _normalize_platform(self, value: Any) -> str:
        raw = str(value or "").strip().lower()
        aliases = {
            "xiaohongshu": "小红书",
            "red": "小红书",
            "小红书": "小红书",
            "douyin": "抖音",
            "抖音": "抖音",
            "tiktok": "抖音",
            "视频号": "视频号",
            "channels": "视频号",
            "wechat_channels": "视频号",
            "wx": "视频号",
        }
        mapped = aliases.get(raw)
        if mapped in SUPPORTED_PLATFORMS:
            return mapped
        return "小红书"

    def import_data(self, raw_text: str):
        lines = [ln.strip() for ln in raw_text.strip().splitlines() if ln.strip()]
        if len(lines) < 2:
            return {"ok": False, "message": "数据至少需要标题行和一行内容"}

        delimiter = "," if lines[0].count(",") >= lines[0].count("\t") else "\t"
        reader = csv.DictReader(lines, delimiter=delimiter)

        new_records = []
        for row in reader:
            item = {
                "platform": self._normalize_platform(row.get("platform") or row.get("平台")),
                "title": row.get("title") or row.get("标题") or "",
                "plays": self._safe_int(row.get("plays") or row.get("播放")),
                "likes": self._safe_int(row.get("likes") or row.get("点赞")),
                "followers": self._safe_int(row.get("followers") or row.get("涨粉")),
                "comments": self._safe_int(row.get("comments") or row.get("评论")),
                "shares": self._safe_int(row.get("shares") or row.get("分享")),
                "created_at": row.get("created_at") or datetime.now().isoformat(),
            }
            interactions = item["likes"] + item["comments"] + item["shares"]
            item["engagement_rate"] = round(interactions / item["plays"], 4) if item["plays"] else 0
            new_records.append(item)

        records = self.records_repo.load()
        records.extend(new_records)
        self.records_repo.save(records)

        return {"ok": True, "count": len(new_records), "message": f"成功导入 {len(new_records)} 条"}

    def get_dashboard(self, platform: str = "ALL"):
        records = self.records_repo.load()
        filtered = [r for r in records if platform == "ALL" or r.get("platform") == platform]

        totals = {
            "plays": sum(self._safe_int(r.get("plays")) for r in filtered),
            "likes": sum(self._safe_int(r.get("likes")) for r in filtered),
            "followers": sum(self._safe_int(r.get("followers")) for r in filtered),
        }
        interactions = sum(
            self._safe_int(r.get("likes")) + self._safe_int(r.get("comments")) + self._safe_int(r.get("shares"))
            for r in filtered
        )
        totals["engagement_rate"] = round(interactions / totals["plays"], 4) if totals["plays"] else 0

        best_item = None
        if filtered:
            best_item = max(filtered, key=lambda x: x.get("engagement_rate", 0))

        platforms = SUPPORTED_PLATFORMS
        return {
            "totals": totals,
            "best": best_item,
            "platforms": platforms,
            "rows": filtered,
        }

    def export_data(self, platform: str = "ALL", kind: str = "csv"):
        dashboard = self.get_dashboard(platform)
        rows = dashboard["rows"]
        if not rows:
            return {"ok": False, "message": "没有可导出数据"}

        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        if kind.lower() == "excel":
            filename = EXPORT_DIR / f"dashboard_{platform}_{ts}.xlsx"
            self._export_excel(filename, rows)
        else:
            filename = EXPORT_DIR / f"dashboard_{platform}_{ts}.csv"
            self._export_csv(filename, rows)

        return {"ok": True, "file": str(filename), "message": f"导出成功: {filename.name}"}

    def _export_csv(self, path: Path, rows: List[Dict[str, Any]]):
        keys = ["platform", "title", "plays", "likes", "followers", "comments", "shares", "engagement_rate", "created_at"]
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(rows)

    def _export_excel(self, path: Path, rows: List[Dict[str, Any]]):
        try:
            from openpyxl import Workbook
        except ImportError:
            self._export_csv(path.with_suffix(".csv"), rows)
            return

        keys = ["platform", "title", "plays", "likes", "followers", "comments", "shares", "engagement_rate", "created_at"]
        wb = Workbook()
        ws = wb.active
        ws.append(keys)
        for row in rows:
            ws.append([row.get(k) for k in keys])
        wb.save(path)

    def list_plans(self):
        return self.plans_repo.load()

    def add_plan(self, plan: Dict[str, Any]):
        plans = self.plans_repo.load()
        plan_id = f"p{int(datetime.now().timestamp() * 1000)}"
        plan["id"] = plan_id
        plan["platform"] = self._normalize_platform(plan.get("platform"))
        plan["status"] = plan.get("status", "pending")
        plan["note"] = plan.get("note") or "注意：本工具仅做提醒，实际发布需遵循平台 API/客户端限制。"
        plans.append(plan)
        self.plans_repo.save(plans)
        return {"ok": True, "plan": plan}

    def get_due_reminders(self):
        now = datetime.now()
        due_items = []
        for plan in self.plans_repo.load():
            pid = plan.get("id")
            if pid in self.notified_plan_ids or plan.get("status") != "pending":
                continue
            try:
                publish_time = datetime.fromisoformat(plan.get("publish_time"))
            except Exception:
                continue
            if now >= publish_time - timedelta(minutes=5):
                due_items.append(plan)
                self.notified_plan_ids.add(pid)
        return due_items


def start_reminder_loop(api: Api, window):
    def loop():
        while True:
            items = api.get_due_reminders()
            if items:
                for plan in items:
                    window.evaluate_js(
                        f"window.onReminder({json.dumps({'title': plan.get('title'), 'publish_time': plan.get('publish_time')}, ensure_ascii=False)});"
                    )
            threading.Event().wait(api.config.reminder_poll_seconds)

    threading.Thread(target=loop, daemon=True).start()


def main():
    api = Api(AppConfig())
    window = webview.create_window(
        "运营自动化助手",
        url=str((BASE_DIR / "app" / "static" / "index.html").as_uri()),
        js_api=api,
        width=1200,
        height=820,
    )

    webview.start(lambda: start_reminder_loop(api, window), debug=False)


if __name__ == "__main__":
    main()
