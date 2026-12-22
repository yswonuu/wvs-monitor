# wvs-monitor
import json
import os
import requests
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

# 從 GitHub Secrets 讀取
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

# 要監控的多個商品：{ "自訂名稱": "商品網址" }
TARGETS = {
    "[日區]TXT原皮": "https://shop.weverse.io/ko/shop/JPY/artists/3/sales/27792",
    "[日區]TXT大娃": "https://shop.weverse.io/ko/shop/JPY/artists/3/sales/68941",
    "[日區]TXT彩娃": "https://shop.weverse.io/ko/shop/JPY/artists/3/sales/31692",
    "[日區]TXT雪人娃": "https://shop.weverse.io/ko/shop/JPY/artists/3/sales/51658",
    "[韓區]TXT原皮": "https://shop.weverse.io/ko/shop/KRW/artists/3/sales/43782",

    "[日區]SVT RIGHT HERE JAPAN球衣": "https://shop.weverse.io/ko/shop/JPY/artists/7/sales/31138",
    "[日區]SVT RIGHT HERE JAPAN扇子": "https://shop.weverse.io/ko/shop/JPY/artists/7/sales/31092",
    "[日區]SVT RIGHT HERE JAPAN外套": "https://shop.weverse.io/ko/shop/JPY/artists/7/sales/31139",
    "[韓區]Miniteen站姿": "https://shop.weverse.io/ko/shop/KRW/artists/7/sales/42410",
    "[韓區]Nanabnb毛帽": "https://shop.weverse.io/ko/shop/KRW/artists/7/sales/40079",
}

STATUS_FILE = "status.json"
TW_TZ = timezone(timedelta(hours=8))


def load_status() -> dict:
    if os.path.exists(STATUS_FILE):
        with open(STATUS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_status(status: dict):
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)


def send_tg_message(text: str):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        print("[警告] 未設定 TG_BOT_TOKEN 或 TG_CHAT_ID")
        return
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TG_CHAT_ID,
        "text": text,
        "disable_web_page_preview": False,
    }
    try:
        r = requests.post(url, json=payload, timeout=15)
        if r.status_code != 200:
            print(f"[TG 失敗] {r.status_code} {r.text}")
    except Exception as e:
        print(f"[TG 錯誤] {e}")


def check_product_in_stock(page, url: str) -> tuple[bool, str]:
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)

        # 只抓取頁面上所有 button 的文字（避免被頁面其他區塊干擾）
        buttons = page.locator("button").all_inner_texts()
        button_texts = " | ".join(t.strip().lower() for t in buttons if t.strip())
        print(f"  [偵測到的按鈕] {button_texts[:150]}")

        sold_out_keywords = ["售罄", "sold out", "품절", "品切れ", "已售完"]
        in_stock_keywords = ["立即購買", "加入購物車", "buy now", "add to cart", "바로구매", "장바구니"]

        has_sold_out = any(k in button_texts for k in sold_out_keywords)
        has_in_stock = any(k in button_texts for k in in_stock_keywords)

        # 如果按鈕中有出現售罄，一律優先視為缺貨
        if has_sold_out:
            return False, "sold_out"
        elif has_in_stock:
            return True, "in_stock"
        else:
            return False, "unknown"
    except Exception as e:
        print(f"[讀取錯誤] {url} -> {e}")
        return False, "error"


def main():
    now = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S")
    last_status = load_status()
    new_status = dict(last_status)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="zh-TW"
        )
        page = context.new_page()

        for name, url in TARGETS.items():
            in_stock, current_state = check_product_in_stock(page, url)
            prev_state = last_status.get(name, "sold_out")
            print(f"[{now}] {name}: {prev_state} -> {current_state}")

            if in_stock and prev_state != "in_stock":
                msg = (
                    f"🚨 WVS 補貨通知！\n\n"
                    f"📦 商品：{name}\n"
                    f"⏰ 時間：{now}\n"
                    f"🔗 連結：{url}"
                )
                send_tg_message(msg)
                new_status[name] = "in_stock"
            elif current_state == "sold_out":
                new_status[name] = "sold_out"

        browser.close()

    save_status(new_status)


if __name__ == "__main__":
    main()
