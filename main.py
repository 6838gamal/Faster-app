import os
import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from .salla_api import get_products_with_images, upload_optimized_image
from .image_processor import optimize_image_and_upload
from typing import Optional, List
from PIL import Image
from io import BytesIO

# تحميل متغيرات البيئة
load_dotenv()

# تهيئة تطبيق FastAPI
app = FastAPI(
    title="Salla Speed Optimizer Backend",
    description="تطبيق لتحسين سرعة متاجر سلة عبر معالجة الصور وتحليل PageSpeed Insights.",
    version="1.0.0"
)

# --- متغيرات البيئة ---
SALLA_CLIENT_ID = os.getenv("SALLA_CLIENT_ID")
SALLA_CLIENT_SECRET = os.getenv("SALLA_CLIENT_SECRET")
SALLA_REDIRECT_URI = os.getenv("SALLA_REDIRECT_URI")
PAGESPEED_API_KEY = os.getenv("PAGESPEED_API_KEY")
SECRET_KEY = os.getenv("SECRET_KEY")

# --- نماذج البيانات (Pydantic Models) ---

class Store(BaseModel):
    """نموذج لبيانات المتجر"""
    merchant_id: int
    access_token: str
    store_url: str
    initial_pagespeed_score: Optional[int] = None
    final_pagespeed_score: Optional[int] = None
    status: str = "initial"

class ProductImage(BaseModel):
    """نموذج لبيانات صورة المنتج"""
    product_id: int
    original_url: str
    optimized_url: Optional[str] = None
    status: str = "pending"

class PageSpeedReport(BaseModel):
    """نموذج لتقرير PageSpeed Insights"""
    score: int
    url: str
    strategy: str
    date: str

# --- تخزين البيانات (للتجربة، سيتم استبداله بقاعدة بيانات حقيقية لاحقاً) ---
# سنستخدم قاموس بسيط لتخزين بيانات المتجر وصور المنتجات
# المفتاح هو merchant_id
STORE_DATA = {} # type: dict[int, Store]
IMAGE_QUEUE = {} # type: dict[int, List[ProductImage]]

# --- وظائف مساعدة ---

def get_pagespeed_score(url: str, strategy: str = "mobile") -> Optional[int]:
    """جلب درجة أداء Google PageSpeed Insights"""
    if not PAGESPEED_API_KEY:
        print("PAGESPEED_API_KEY غير متوفر.")
        return None

    api_url = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
    params = {
        "url": url,
        "strategy": strategy,
        "key": PAGESPEED_API_KEY
    }
    try:
        response = requests.get(api_url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        # الدرجة هي رقم بين 0 و 100
        score = data.get("lighthouseResult", {}).get("categories", {}).get("performance", {}).get("score")
        if score is not None:
            return int(score * 100)
        return None
    except requests.RequestException as e:
        print(f"خطأ في جلب تقرير PageSpeed: {e}")
        return None

# --- نقاط النهاية (Endpoints) ---

@app.get("/")
def read_root():
    """نقطة نهاية صحية للتطبيق"""
    return {"message": "Salla Speed Optimizer Backend يعمل بنجاح!", "status": "ok"}

# --- المرحلة 1: التحليل الأولي (قبل) ---

@app.post("/api/v1/analyze/initial")
async def initial_analysis(store_data: Store, background_tasks: BackgroundTasks):
    """بدء التحليل الأولي للمتجر وجلب تقرير PageSpeed Insights (التقرير قبل)"""
    if store_data.merchant_id in STORE_DATA:
        raise HTTPException(status_code=400, detail="المتجر مسجل بالفعل.")

    # تخزين بيانات المتجر
    STORE_DATA[store_data.merchant_id] = store_data
    
    # بدء مهمة جلب تقرير PageSpeed في الخلفية
    background_tasks.add_task(run_initial_pagespeed_analysis, store_data.merchant_id, store_data.store_url)

    return {"message": "تم بدء التحليل الأولي بنجاح. سيتم تحديث حالة المتجر قريباً.", "merchant_id": store_data.merchant_id}

def run_initial_pagespeed_analysis(merchant_id: int, store_url: str):
    """تنفيذ تحليل PageSpeed Insights الأولي"""
    score = get_pagespeed_score(store_url)
    
    if score is not None:
        store = STORE_DATA[merchant_id]
        store.initial_pagespeed_score = score
        store.status = "initial_analysis_completed"
        print(f"تم الانتهاء من التحليل الأولي للمتجر {merchant_id}. النتيجة: {score}")
    else:
        # يمكن إضافة منطق لإعادة المحاولة أو تسجيل الخطأ
        print(f"فشل التحليل الأولي للمتجر {merchant_id}.")

# --- المرحلة 2: التحسين والمعالجة (بعد) ---

@app.post("/api/v1/optimize/start/{merchant_id}")
async def start_optimization(merchant_id: int, background_tasks: BackgroundTasks):
    """بدء عملية جلب المنتجات، معالجة الصور، وإعادة الرفع"""
    if merchant_id not in STORE_DATA:
        raise HTTPException(status_code=404, detail="المتجر غير موجود.")
    
    store = STORE_DATA[merchant_id]
    if store.status != "initial_analysis_completed":
        raise HTTPException(status_code=400, detail="يجب إكمال التحليل الأولي قبل بدء التحسين.")

    store.status = "processing"
    
    # بدء مهمة جلب المنتجات ومعالجة الصور في الخلفية
    background_tasks.add_task(process_store_optimization, merchant_id, store.access_token)

    return {"message": "تم بدء عملية التحسين بنجاح. سيتم معالجة الصور في الخلفية.", "merchant_id": merchant_id}

def process_store_optimization(merchant_id: int, access_token: str):
    """سير عمل التحسين الكامل: جلب، معالجة، رفع، تحليل نهائي"""
    print(f"بدء عملية التحسين للمتجر {merchant_id}...")
    
    # 1. جلب المنتجات والصور
    products_images = get_products_with_images(access_token)
    
    if not products_images:
        print(f"لم يتم العثور على صور للمتجر {merchant_id}.")
        STORE_DATA[merchant_id].status = "completed_no_images"
        return

    # تخزين الصور في قائمة الانتظار
    IMAGE_QUEUE[merchant_id] = [ProductImage(**img) for img in products_images]
    print(f"تم جلب {len(IMAGE_QUEUE[merchant_id])} صورة للمتجر {merchant_id}.")

        # 2. معالجة الصور
    for image_data in IMAGE_QUEUE[merchant_id]:
        optimize_and_upload_image(merchant_id, access_token, image_data)

    # 3. بعد الانتهاء من المعالجة
    run_final_pagespeed_analysis(merchant_id, STORE_DATA[merchant_id].store_url)
    
    # يتم تحديث الحالة إلى "completed" داخل run_final_pagespeed_analysis
    print(f"تم الانتهاء من عملية التحسين للمتجر {merchant_id}.")

def optimize_and_upload_image(merchant_id: int, access_token: str, image_data: ProductImage):
    """تحميل، معالجة، ورفع صورة واحدة"""
    # نستخدم الوظيفة التي تم تطويرها في image_processor.py
    optimize_image_and_upload(merchant_id, access_token, image_data)

def run_final_pagespeed_analysis(merchant_id: int, store_url: str):
    """تنفيذ تحليل PageSpeed Insights النهائي"""
    score = get_pagespeed_score(store_url)
    if score is not None:
        store = STORE_DATA[merchant_id]
        store.final_pagespeed_score = score
        store.status = "completed"
        print(f"تم الانتهاء من التحليل النهائي للمتجر {merchant_id}. النتيجة: {score}")
    else:
        store = STORE_DATA[merchant_id]
        store.status = "completed_with_error"
        print(f"فشل التحليل النهائي للمتجر {merchant_id}.")

@app.get("/api/v1/report/{merchant_id}")
def get_report(merchant_id: int):
    """عرض تقرير "قبل وبعد" النهائي"""
    if merchant_id not in STORE_DATA:
        raise HTTPException(status_code=404, detail="المتجر غير موجود.")
    
    store = STORE_DATA[merchant_id]
    
    if store.status != "completed":
        return {
            "message": "التقرير غير جاهز بعد.",
            "status": store.status,
            "initial_score": store.initial_pagespeed_score
        }

    return {
        "message": "تقرير تحسين السرعة",
        "initial_score": store.initial_pagespeed_score,
        "final_score": store.final_pagespeed_score,
        "improvement": store.final_pagespeed_score - store.initial_pagespeed_score,
        "status": store.status
    }

# --- نقطة نهاية لعرض حالة المتجر (للتجربة) ---

# سيتم تطوير هذه الوظائف في المراحل القادمة
# @app.post("/api/v1/optimize/start")
# async def start_optimization(merchant_id: int, background_tasks: BackgroundTasks):
#     """بدء عملية جلب المنتجات، معالجة الصور، وإعادة الرفع"""
#     pass

# @app.get("/api/v1/report/{merchant_id}")
# def get_report(merchant_id: int):
#     """عرض تقرير "قبل وبعد" النهائي"""
#     pass

# --- نقطة نهاية لتجربة PageSpeed API (اختياري) ---
@app.get("/api/v1/test/pagespeed")
def test_pagespeed(url: str):
    """اختبار جلب درجة PageSpeed Insights لـ URL معين"""
    score = get_pagespeed_score(url)
    if score is None:
        raise HTTPException(status_code=500, detail="فشل في جلب تقرير PageSpeed.")
    return {"url": url, "score": score}

# --- نقطة نهاية لعرض حالة المتجر (للتجربة) ---
@app.get("/api/v1/store/{merchant_id}")
def get_store_status(merchant_id: int):
    """عرض حالة المتجر"""
    if merchant_id not in STORE_DATA:
        raise HTTPException(status_code=404, detail="المتجر غير موجود.")
    return STORE_DATA[merchant_id]

# ملاحظة: يجب تشغيل التطبيق باستخدام uvicorn:
# uvicorn main:app --reload --host 0.0.0.0 --port 8000
