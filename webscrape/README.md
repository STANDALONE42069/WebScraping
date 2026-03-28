# 🎴 Pokemon Card Auction Scraper

ดึงราคาประมูลการ์ด Pokémon สูงสุดจากกลุ่ม Facebook (ภาษาไทย)
โดยใช้ Playwright (Python) ทำงานบน localhost

---

## 📋 ขั้นตอนการติดตั้ง

### 1. ติดตั้ง Python dependencies
```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. ตั้งค่า .env
แก้ไขไฟล์ `.env` ใส่ข้อมูลของตัวเอง:
```
FB_EMAIL=อีเมล Facebook ของคุณ
FB_PASSWORD=รหัสผ่าน Facebook
GROUP_URL=https://www.facebook.com/groups/ID_กลุ่ม
SEARCH_KEYWORD=ชื่อการ์ดที่ต้องการ เช่น ลิซาร์ดอน
```

### 3. รันโปรแกรม
```bash
python scraper.py
```

---

## 🔄 Flow การทำงาน

```
ภาพการ์ด
    │
    ▼
[1] LOGIN
    - โหลด session จาก fb_session.json (ถ้ามี)
    - ถ้าไม่มี → กรอก email/password อัตโนมัติ
    - รองรับ 2FA (กด Enter หลังยืนยัน)
    │
    ▼
[2] เข้า GROUP + ค้นหาโพสต์
    - ไปที่ GROUP_URL/search/?q=KEYWORD
    - Scroll เพื่อโหลดโพสต์เพิ่ม
    - เก็บ URL โพสต์ทั้งหมด
    │
    ▼
[3] อ่าน POST + COMMENT
    - เปิดทีละโพสต์
    - กด "ดูเพิ่มเติม" เพื่อโหลดคอมเมนต์ครบ
    - ดึงชื่อผู้ใช้ + ข้อความคอมเมนต์
    │
    ▼
[4] REGEX หาตัวเลข
    - "500ครับ"    → 500
    - "1,200 บาท"  → 1200
    - "฿800"       → 800
    - "ราคา 600"   → 600
    │
    ▼
[5] หาค่าสูงสุด
    - เรียงราคาทุก bid
    - แสดงผู้ชนะ + ราคา
    - บันทึก auction_results.json
```

---

## 📁 ไฟล์ที่สร้าง

| ไฟล์ | คำอธิบาย |
|------|----------|
| `fb_session.json` | เก็บ cookies ไม่ต้อง login ซ้ำ |
| `auction_results.json` | ผลลัพธ์ราคาประมูลทั้งหมด |

---

## ⚙️ ตัวเลือกเพิ่มเติม

### รัน headless (ไม่เปิดหน้าต่าง browser)
แก้ไขใน `scraper.py`:
```python
browser = await pw.chromium.launch(headless=True, ...)
```

### จำกัดจำนวนโพสต์
```python
for post in posts[:10]:   # เพิ่มเป็น 10 โพสต์
```

---

## ⚠️ หมายเหตุ

- ใช้บัญชี Facebook ส่วนตัว ไม่ควรใช้บัญชีหลัก
- Facebook อาจ block ถ้า scrape เร็วเกินไป (slow_mo=500 ช่วยได้)
- session หมดอายุทุก ~90 วัน ต้อง login ใหม่
- ลบ `fb_session.json` เพื่อ login ใหม่
