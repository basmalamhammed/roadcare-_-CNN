# RoadCare — عقد الـ API (API Contract)

العقد ده هو "الاتفاق" بين الفرق. أي فريق يقدر يشتغل لوحده طالما ملتزم بالشكل ده.

- Base URL: `http://localhost:8000`
- كل الردود JSON
- التوثيق التفاعلي: `http://localhost:8000/docs`

## 1. الحالات (Status)

```
new  ->  confirmed  ->  in_progress  ->  resolved
              \-> rejected
```

| الحالة | المعنى |
|---|---|
| `new` | بلاغ جديد وصل من المواطن |
| `confirmed` | الموظف راجعه وأكده |
| `in_progress` | فريق الصيانة بدأ التنفيذ |
| `resolved` | تم الإصلاح (مع صورة بعد الإصلاح) |
| `rejected` | البلاغ مرفوض (مش مشكلة حقيقية / مكرر) |

## 2. أنواع الضرر (damage_type)

`pothole` (حفرة) — `crack` (شرخ) — `none` (مفيش ضرر)

## 3. شكل البلاغ (Report)

```json
{
  "id": 1,
  "tracking_code": "RC-000001",
  "damage_type": "pothole",
  "confidence": 0.91,
  "severity": "high",
  "priority_score": 78,
  "status": "new",
  "lat": 30.7865,
  "lng": 31.0004,
  "image_url": "/images/rc-000001.jpg",
  "after_image_url": null,
  "reports_count": 1,
  "created_at": "2026-12-08T10:30:00"
}
```

- `severity`: `low` / `medium` / `high` (بقواعد واضحة، مش من الـ confidence)
- `priority_score`: من 0 إلى 100

## 4. الـ Endpoints

### AI Service (فريق AI)

| Method | Path | الوصف |
|---|---|---|
| POST | `/predict` | يستقبل صورة ويرجّع `damage_type` و`confidence` و`bbox` |

رد `/predict`:
```json
{ "damage_type": "pothole", "confidence": 0.91, "bbox": [120, 80, 340, 260] }
```
`bbox` = `[x1, y1, x2, y2]` بالبكسل، أو `null` لو الموديل لسه ما بيحددش المكان.

### المواطن (فريق Citizen App)

| Method | Path | الوصف |
|---|---|---|
| POST | `/reports` | إرسال بلاغ (صورة + lat + lng) |
| GET | `/reports/{tracking_code}` | متابعة بلاغ برقم المتابعة |

`POST /reports` — `multipart/form-data`: `image` (ملف) و`lat` و`lng`.

### الجهة المسؤولة (فريق Dashboard)

| Method | Path | الوصف |
|---|---|---|
| GET | `/reports` | كل البلاغات (فلتر اختياري: `?status=new`) |
| PATCH | `/reports/{id}/status` | تغيير الحالة: `{"status": "confirmed"}` |
| GET | `/stats` | إحصائيات للوحة التحكم |

رد `/stats`:
```json
{
  "total": 12,
  "by_status": {"new": 4, "confirmed": 3, "in_progress": 2, "resolved": 3},
  "by_type": {"pothole": 8, "crack": 4},
  "avg_resolution_hours": 36.5
}
```

## 5. قواعد مهمة

1. أي تغيير في العقد يتم **بالاتفاق** وبيتسجل هنا.
2. الـ Frontend يشتغل على الـ Mock API لحد ما الـ Backend الحقيقي يجهز.
3. الـ Mock والـ Backend الحقيقي لازم يرجّعوا **نفس الشكل بالضبط**.