import os
import logging
import math
import base64
import threading
import time
from fastapi import (
    FastAPI,
    UploadFile,
    File,
    HTTPException,
    Request,
    Form,
    Query,
    Depends,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
import shutil
import uuid
from datetime import datetime
from typing import Optional

from config import config, SERVERLESS
from services.audio_processor import load_and_preprocess_audio
from services.ai_classifier import ANIMALS
from services.yamnet_classifier import ANIMAL_CLASS_MAP, yamnet_classifier
from services.nlp_translator import translator
from services.murf_integration import murf_client
from services.sarvam_integration import (
    SarvamTTSClient,
    VOICES_BY_LANGUAGE,
    DEFAULT_VOICES,
    validate_speaker,
)
from services.sarvam_llm import llm_translator
from services.elevenlabs_demo import SYNTHETIC_NOTICE, all_sounds, checked_demo_asset
from petcare.database import init_db, _use_supabase, _supabase, get_conn
from petcare.router import petcare_router
from auth_router import router as auth_router
from billing_router import router as billing_router
import auth as audio_auth
from auth import (
    get_current_user,
    get_optional_user,
    check_conversion_allowed,
    reserve_conversion,
    confirm_conversion,
    release_conversion,
    get_user_conversions_used,
)

# Initialize SARVAM TTS client (primary)
sarvam_client = SarvamTTSClient()

# Intense emotions map to the "_intense" demo audio variant
INTENSE_EMOTIONS = {
    "Angry",
    "Excited",
    "Scared",
    "Pain",
    "Aggressive",
    "Alert",
    "Demanding",
    "Bossy",
    "Mischievous",
}

DEFAULT_LANGUAGE = config.SARVAM_LANGUAGE

# Normalize short language codes (e.g. "hi" -> "hi-IN") for SARVAM TTS
LANG_BY_ALPHA2 = {v.split("-")[0]: v for v in SarvamTTSClient.LANGUAGE_CODES.values()}


def normalize_language(language: Optional[str]) -> str:
    if not language:
        return DEFAULT_LANGUAGE
    lang = language.strip()
    if "-" not in lang and lang.lower() in LANG_BY_ALPHA2:
        return LANG_BY_ALPHA2[lang.lower()]
    return lang


def demo_audio_variant(emotion: str) -> str:
    return "intense" if emotion in INTENSE_EMOTIONS else "calm"


def demo_audio_url_for(animal: str, emotion: str) -> Optional[str]:
    """Path to the canned animal sound for a given animal+emotion."""
    animal_key = animal.lower()
    variant = demo_audio_variant(emotion)
    if os.path.exists(
        os.path.join(config.DEMO_AUDIO_DIR, f"{animal_key}_{variant}.wav")
    ):
        return f"/demo-audio/{animal_key}_{variant}.wav"
    return None


def finalize_translation(
    english_text: str, animal: str, emotion: str, language: Optional[str] = None
) -> str:
    """Apply LLM multilingual translation when enabled; otherwise keep English."""
    lang = normalize_language(language)
    if (
        config.USE_SARVAM_LLM
        and llm_translator.api_key
        and lang.lower() != "en-in"
        and lang.lower() != "en"
    ):
        translated = llm_translator.translate(
            english_text, animal, emotion, target_language=lang
        )
        if translated and translated.strip("\n") != "":
            return translated
    return english_text


def generate_tts_audio(
    text: str, speaker: Optional[str] = None, language: Optional[str] = None
) -> Optional[bytes]:
    """Generate TTS audio using SARVAM (primary) or Murf (fallback)."""
    # SARVAM is primary TTS
    if getattr(config, "USE_SARVAM", True) and sarvam_client.api_key:
        logger.info("Generating TTS with SARVAM (primary)...")
        lang = normalize_language(language)
        resolved_speaker = validate_speaker(speaker or config.SARVAM_VOICE_ID, lang)
        result = sarvam_client.generate_speech(
            text=text,
            language_code=lang,
            speaker=resolved_speaker,
            save_path=None,
        )
        if result["success"] and result.get("audio_data"):
            return result["audio_data"]
        else:
            logger.warning("SARVAM TTS failed; no automatic provider fallback")
            return None

    # Fallback to Murf
    if config.MURF_API_KEY and normalize_language(language) == "en-IN":
        logger.info("Generating TTS with configured English-only Murf adapter")
        return murf_client.generate_speech(text, retries=0)

    return None


# Setup logging
config.setup_logging()
logger = logging.getLogger(__name__)

# Validate configuration (non-fatal on serverless — API keys are set via Vercel env vars)
try:
    config.validate()
    logger.info("Configuration validated successfully")
except ValueError as e:
    logger.warning(f"Configuration validation warning: {e}")
    if config.ENVIRONMENT == "production" and not SERVERLESS:
        raise

# Startup environment checks (non-fatal warnings)
if config.ENVIRONMENT == "production":
    if not config.SARVAM_API_KEY:
        logger.warning("SARVAM_API_KEY not set — TTS/translation will be degraded")
    if not config.ELEVENLABS_API_KEY:
        logger.warning(
            "ELEVENLABS_API_KEY not set — demo sound effects will be unavailable"
        )
    if not config.MURF_API_KEY:
        logger.warning("MURF_API_KEY not set — TTS fallback unavailable")
    if not config.SUPABASE_URL:
        logger.warning(
            "SUPABASE_URL not set — using in-memory SQLite (data resets on cold start)"
        )
    if not config.SUPABASE_JWT_SECRET:
        logger.warning("SUPABASE_JWT_SECRET not set — running in demo auth mode")

# Initialize FastAPI app
app = FastAPI(
    title="ZooLingo API",
    description="Experimental animal audio-event review API; not a translation or diagnosis system",
    version="1.0.0",
    docs_url="/docs" if config.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if config.ENVIRONMENT != "production" else None,
)

# CORS Setup - Allow frontend origins
allowed_origins = config.ALLOWED_ORIGINS
if "*" not in allowed_origins:
    # Add common development origins
    allowed_origins.extend(
        [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
        ]
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure temp directory exists
os.makedirs(config.UPLOAD_DIR, exist_ok=True)

# PetCare: create tables + seed (idempotent; :memory: fallback on read-only serverless FS)
init_db()
app.include_router(petcare_router)
app.include_router(auth_router)
app.include_router(billing_router)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = datetime.now()
    logger.info("Request received: %s", request.method)

    response = await call_next(request)

    duration = (datetime.now() - start_time).total_seconds()
    logger.info(f"Response: {response.status_code} - Duration: {duration:.2f}s")

    # Metrics counter
    route = request.scope.get("route")
    path = getattr(route, "path", "unmatched")
    METHOD_COUNT[path] = METHOD_COUNT.get(path, 0) + 1
    STATUS_COUNT[response.status_code] = STATUS_COUNT.get(response.status_code, 0) + 1

    return response


# Prometheus-style metrics endpoint
METHOD_COUNT: dict = {}
STATUS_COUNT: dict = {}


@app.get("/metrics")
def metrics():
    """Simple metrics endpoint for monitoring."""
    return {
        "requests_by_endpoint": METHOD_COUNT,
        "responses_by_status": STATUS_COUNT,
        "total_requests": sum(METHOD_COUNT.values()),
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "ZooLingo API is running",
        "status": "active",
        "version": "1.0.0",
        "environment": config.ENVIRONMENT,
        "endpoints": {
            "health": "/health",
            "docs": "/docs" if config.ENVIRONMENT != "production" else "disabled",
            "process_audio": "/api/process-audio",
            "demo": "/api/demo/{demo_id}",
            "config": "/api/config",
        },
    }


@app.get("/health")
async def health_check():
    """Health check endpoint for monitoring"""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "api": "operational",
            "sarvam_integration": "operational"
            if config.SARVAM_API_KEY
            else "degraded",
            "sarvam_llm_translation": "operational"
            if (config.SARVAM_API_KEY and config.USE_SARVAM_LLM)
            else "degraded",
            "murf_integration": "operational" if config.MURF_API_KEY else "degraded",
            "elevenlabs_sfx": "prerecorded_review_only",
            "classifier": "degraded",
        },
    }

    # Check database (Supabase or SQLite)
    if _use_supabase() and _supabase:
        try:
            # Test Supabase connectivity by fetching pets
            _supabase.get_pets("health_check")
            health_status["services"]["database"] = "operational (supabase)"
        except Exception:
            health_status["services"]["database"] = "degraded"
    else:
        try:
            conn = get_conn()
            conn.execute("SELECT 1")
            health_status["services"]["database"] = "operational (sqlite)"
        except Exception:
            health_status["services"]["database"] = "degraded"

    # Health must not load model weights or claim readiness for unavailable inference.
    if yamnet_classifier._model is not None:
        health_status["services"]["classifier"] = "loaded"
        health_status["services"]["ml_model"] = "loaded_unvalidated"
    elif yamnet_classifier.model_url and os.path.isdir(yamnet_classifier.model_url):
        health_status["services"]["ml_model"] = "configured_not_loaded"
    else:
        health_status["services"]["ml_model"] = "local_model_unavailable"

    # Overall status
    if any(v == "degraded" for v in health_status["services"].values()):
        health_status["status"] = "degraded"

    return health_status


@app.get("/api/config")
async def get_config():
    """Get non-sensitive configuration info"""
    return {
        "environment": config.ENVIRONMENT,
        "max_upload_size_mb": config.MAX_UPLOAD_SIZE / (1024 * 1024),
        "allowed_extensions": list(config.ALLOWED_EXTENSIONS),
        "sarvam_configured": bool(config.SARVAM_API_KEY),
        "sarvam_language": config.SARVAM_LANGUAGE,
        "sarvam_llm_translation": bool(config.USE_SARVAM_LLM),
        "murf_configured": bool(config.MURF_API_KEY),
        "elevenlabs_configured": False,
        "elevenlabs_mode": "offline_review_only",
        "max_clip_seconds": 5,
        "voices": VOICES_BY_LANGUAGE,
        "default_voice": config.SARVAM_VOICE_ID,
        "supported_animals": translator.get_supported_animals(),
        "supported_emotions": translator.get_supported_emotions(),
        "supported_languages": config.SUPPORTED_LANGUAGES
        if hasattr(config, "SUPPORTED_LANGUAGES")
        else None,
    }


@app.get("/api/languages")
async def get_languages():
    """List languages available for translation + TTS (English + Hindi MVP)."""
    languages = []
    for lang in config.SUPPORTED_LANGUAGES:
        code = lang if isinstance(lang, str) else lang.get("code")
        languages.append(
            {
                "code": code,
                "name": lang if isinstance(lang, str) else lang.get("name", code),
                "voices": VOICES_BY_LANGUAGE.get(code, []),
                "default_voice": DEFAULT_VOICES.get(code, config.SARVAM_VOICE_ID),
            }
        )
    return {
        "default": DEFAULT_LANGUAGE,
        "llm_enabled": config.USE_SARVAM_LLM and bool(config.SARVAM_API_KEY),
        "languages": languages,
    }


def validate_file_extension(filename: str) -> bool:
    """Validate file extension"""
    ext = filename.split(".")[-1].lower()
    return ext in config.ALLOWED_EXTENSIONS


# Local single-worker admission control only. Distributed limits require a
# shared atomic quota/rate store before public production deployment.
_audio_admission_lock = threading.Lock()
_audio_inflight = set()
_audio_last = {}
MAX_AUDIO_INFLIGHT = 2
MAX_AUDIO_REQUESTS_PER_MINUTE = 6
MAX_AUDIO_ACTORS = 1024
MAX_TTS_BYTES = 256 * 1024


def admit_audio(user_id):
    now = time.monotonic()
    with _audio_admission_lock:
        for actor in list(_audio_last):
            if now - _audio_last[actor][0] >= 60 and actor not in _audio_inflight:
                del _audio_last[actor]
        if user_id in _audio_inflight or len(_audio_inflight) >= MAX_AUDIO_INFLIGHT:
            return False
        if user_id not in _audio_last and len(_audio_last) >= MAX_AUDIO_ACTORS:
            return False
        window, count = _audio_last.get(user_id, (now, 0))
        if now - window >= 60:
            window, count = now, 0
        if count >= MAX_AUDIO_REQUESTS_PER_MINUTE:
            return False
        _audio_last[user_id] = (window, count + 1)
        _audio_inflight.add(user_id)
        return True


def release_audio(user_id):
    with _audio_admission_lock:
        _audio_inflight.discard(user_id)


def observed_event(classification):
    """Use only finite, known, animal-associated AudioSet events, never emotions."""
    animal = classification.get("animal")
    allowed = ANIMAL_CLASS_MAP.get(animal, {})
    evidence = classification.get("evidence")
    if not isinstance(evidence, list):
        return None
    valid = [
        item
        for item in evidence[:20]
        if isinstance(item, dict)
        and isinstance(item.get("class"), str)
        and item["class"] in allowed
        and type(item.get("score")) in (int, float)
        and math.isfinite(item["score"])
        and 0.5 <= item["score"] <= 1
    ]
    return max(valid, key=lambda item: item["score"]) if valid else None


def observation_text(animal, event, language):
    if normalize_language(language).lower().startswith("hi"):
        return (
            f"ऑडियो में {animal} से जुड़ी ध्वनि ({event}) का संभावित संकेत है। "
            "इससे पशु की भावना, इरादे या स्वास्थ्य का पता नहीं चलता।"
        )
    return (
        f"Possible {animal.lower()}-associated audio event: {event}. "
        "This does not determine an animal's emotion, intent or health."
    )


async def get_audio_user(
    user: dict = Depends(get_current_user),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(audio_auth.security),
):
    """Do not allow the existing shared demo-account fallback to upload audio."""
    claims = (
        audio_auth.decode_supabase_token(credentials.credentials)
        if credentials and audio_auth.SUPABASE_JWT_SECRET
        else None
    )
    if not (
        claims
        and claims.get("sub") == user.get("id")
        and claims.get("role") == "authenticated"
        and type(claims.get("exp")) in (int, float)
        and claims["exp"] > time.time()
    ):
        raise HTTPException(
            status_code=401, detail="Authenticated audio access required"
        )
    return user


@app.post("/api/process-audio")
def process_audio(
    file: UploadFile = File(...),
    language: Optional[str] = Form(None),
    voice: Optional[str] = Form(None),
    rights_confirmed: bool = Form(False),
    current_user: dict = Depends(get_audio_user),
):
    """
    Process uploaded animal audio and return translation with TTS.
    Requires authentication. Consumes one conversion from the user's quota.
    """
    user_id = str(current_user["id"])
    if not rights_confirmed:
        raise HTTPException(
            status_code=403, detail="Recording rights confirmation required"
        )
    if not admit_audio(user_id):
        raise HTTPException(
            status_code=429, detail="Audio worker busy or local rate limit reached"
        )
    file_path: Optional[str] = None
    reservation_id: Optional[str] = None

    try:
        logger.info("Processing ephemeral audio")

        # Check and reserve a conversion from the user's quota
        allowed, reason = check_conversion_allowed(current_user)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=reason,
            )
        reservation_id = reserve_conversion(current_user)

        # Validate file extension
        if not file.filename or not validate_file_extension(file.filename):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed: {', '.join(config.ALLOWED_EXTENSIONS)}",
            )

        # Validate file size
        file.file.seek(0, 2)  # Seek to end
        file_size = file.file.tell()
        file.file.seek(0)  # Reset to beginning

        if file_size > config.MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=400,
                detail=f"File too large. Max size: {config.MAX_UPLOAD_SIZE / (1024 * 1024)}MB",
            )

        # Save uploaded file
        file_extension = file.filename.split(".")[-1]
        filename = f"{uuid.uuid4()}.{file_extension}"
        file_path = os.path.join(config.UPLOAD_DIR, filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        logger.info("Ephemeral audio staged")

        # 1. Process Audio
        logger.info("Extracting audio features...")
        features = load_and_preprocess_audio(file_path)
        if features is None:
            raise HTTPException(
                status_code=400,
                detail="Audio unavailable, too short, unreadable or silent. No translation or conversion used.",
            )

        # 2. Classify Emotion/Intent (real YAMNet AudioSet model first, legacy fallback)
        logger.info("Classifying emotion and animal...")
        classification = None
        try:
            yamnet_result = yamnet_classifier.classify(file_path)
            if yamnet_result:
                classification = yamnet_result
                logger.info(
                    f"YAMNet detected [{', '.join(e['class'] for e in yamnet_result.get('evidence', [])[:3])}]"
                )
        except Exception:
            logger.warning("YAMNet classification failed")

        # Never replace unavailable/unknown YAMNet classification with a guessed
        # animal or emotional message. This score is not a calibrated probability.
        if (
            not classification
            or classification.get("classifier") != "yamnet"
            or classification.get("animal") not in ANIMALS
            or not isinstance(classification.get("confidence"), (int, float))
            or not math.isfinite(classification["confidence"])
            or not 0.5 <= classification["confidence"] <= 1
        ):
            raise HTTPException(
                status_code=422,
                detail="Unknown or uncertain audio event, or classifier unavailable. No translation or conversion used.",
            )

        animal = classification["animal"]
        event = observed_event(classification)
        if event is None:
            raise HTTPException(
                status_code=422,
                detail="Unknown or uncertain audio event. No translation or conversion used.",
            )
        confidence = event["score"]

        logger.info(
            "Audio event candidate: %s; uncalibrated score: %s", animal, confidence
        )

        # Deterministic bilingual event descriptions. No LLM can infer intent.
        target_language = normalize_language(language or DEFAULT_LANGUAGE)
        if target_language not in config.SUPPORTED_LANGUAGES:
            raise HTTPException(status_code=400, detail="Unsupported language")
        translation_text = observation_text(animal, event["class"], target_language)

        # Resolve the TTS voice (validated against the target language)
        resolved_voice = validate_speaker(
            voice or config.SARVAM_VOICE_ID, target_language
        )

        if (
            not sarvam_client.api_key
            and config.MURF_API_KEY
            and target_language == "en-IN"
        ):
            resolved_voice = "murf_default_en-US-1"

        # Speech output is optional only in the public canned demo. Here retain
        # conversion success semantics but never save or expose input/output via
        # a public static directory. Keep response size bounded.
        audio_content = None
        if sarvam_client.api_key or config.MURF_API_KEY:
            audio_content = generate_tts_audio(
                translation_text, speaker=resolved_voice, language=target_language
            )
        if (
            not isinstance(audio_content, bytes)
            or not 0 < len(audio_content) <= MAX_TTS_BYTES
        ):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Speech generation unavailable. No conversion used.",
            )
        audio_url = "data:audio/mpeg;base64," + base64.b64encode(audio_content).decode(
            "ascii"
        )
        confirm_conversion(current_user, reservation_id)
        reservation_id = None

        return JSONResponse(
            content={
                "status": "success",
                "message": "Processed successfully",
                "data": {
                    "animal": animal,
                    "emotion": "Not assessed",
                    "audio_event": event["class"],
                    "confidence": confidence,
                    "classifier": classification["classifier"],
                    "model": classification.get("model", "yamnet-local"),
                    "model_provenance": "configured local model; artifact identity not independently verified",
                    "score_type": "uncalibrated_audio_event_score",
                    "interpretation_notice": "Illustrative sound-to-text mapping, not a validated animal emotion, language or diagnosis.",
                    "evidence": [event],
                    "translation": translation_text,
                    "audio_url": audio_url,
                    "language": target_language,
                    "voice": resolved_voice,
                    "conversions_used": get_user_conversions_used(current_user),
                },
            },
            headers={"Cache-Control": "no-store"},
        )

    except HTTPException:
        if reservation_id is not None:
            release_conversion(current_user, reservation_id)
        raise
    except Exception:
        logger.error("Audio processing failed")
        if reservation_id is not None:
            release_conversion(current_user, reservation_id)
        return JSONResponse(
            content={"status": "error", "message": "Internal server error"},
            status_code=500,
        )
    finally:
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
        finally:
            release_audio(user_id)


# Demo endpoint for testing without actual audio
@app.post("/api/demo/{demo_id}")
async def process_demo(
    demo_id: str,
    language: Optional[str] = Query(None),
    voice: Optional[str] = Query(None),
):
    """
    Process a demo sound without actual audio file.
    Useful for demonstrations and testing.
    """
    try:
        logger.info("Processing scripted demo")

        # Parse demo_id (format: "animal-emotion", e.g., "dog-happy")
        parts = demo_id.lower().split("-")
        if len(parts) != 2:
            raise HTTPException(
                status_code=400, detail="Invalid demo ID format. Use 'animal-emotion'"
            )

        animal_key, emotion_key = parts

        # Map to proper case - support all animals and emotions
        animal_map = {
            "dog": "Dog",
            "cat": "Cat",
            "cow": "Cow",
            "lion": "Lion",
            "bird": "Bird",
            "horse": "Horse",
            "elephant": "Elephant",
            "sheep": "Sheep",
            "goat": "Goat",
            "pig": "Pig",
            "chicken": "Chicken",
            "duck": "Duck",
            "monkey": "Monkey",
            "parrot": "Parrot",
            "wolf": "Wolf",
        }
        emotion_map = {
            "happy": "Happy",
            "angry": "Angry",
            "sad": "Sad",
            "hungry": "Hungry",
            "pain": "Pain",
            "excited": "Excited",
            "scared": "Scared",
            "curious": "Curious",
            "playful": "Playful",
            "calm": "Calm",
            "demanding": "Demanding",
            "alert": "Alert",
            "mischievous": "Mischievous",
            "proud": "Proud",
            "bossy": "Bossy",
            "singing": "Singing",
            "chatty": "Chatty",
            "aggressive": "Aggressive",
            "lonely": "Lonely",
        }

        animal = animal_map.get(animal_key)
        emotion = emotion_map.get(emotion_key)

        if not animal or not emotion:
            raise HTTPException(status_code=404, detail="Unknown scripted demo")
        # Public examples are text/static playback only: no paid providers,
        # animal emotion assertion, live classification or quota consumption.
        confidence = None
        target_language = normalize_language(language or DEFAULT_LANGUAGE)
        if target_language not in config.SUPPORTED_LANGUAGES:
            raise HTTPException(status_code=400, detail="Unsupported language")
        translation_text = (
            f"यह {animal} की ध्वनि का एक उदाहरण है, पशु की भावना का परीक्षण नहीं।"
            if target_language.lower().startswith("hi")
            else f"Scripted {animal.lower()} sound example, not an emotional assessment."
        )
        demo_audio_url = demo_audio_url_for(animal, emotion)
        resolved_voice = None
        audio_url = None

        return JSONResponse(
            content={
                "status": "success",
                "message": "Demo processed successfully",
                "data": {
                    "animal": animal,
                    "emotion": "Not assessed",
                    "scripted_scenario": emotion,
                    "confidence": confidence,
                    "translation": translation_text,
                    "audio_url": audio_url,
                    "demo_audio_url": demo_audio_url,
                    "demo_mode": True,
                    "classifier": "scripted_demo",
                    "model": None,
                    "score_type": "not_measured",
                    "interpretation_notice": "Scripted example, not an audio classification or animal emotion assessment.",
                    "language": target_language,
                    "voice": resolved_voice,
                },
            }
        )

    except HTTPException:
        raise
    except Exception:
        logger.error("Scripted demo request failed")
        return JSONResponse(
            content={"status": "error", "message": "Internal server error"},
            status_code=500,
        )


# Get supported animals and emotions
@app.get("/api/supported")
async def get_supported():
    """Get list of supported animals and emotions"""
    return {
        "animals": translator.get_supported_animals(),
        "emotions": translator.get_supported_emotions(),
    }


# Cached synthetic SFX only. No network, model inference or public writes.
@app.get("/api/demo/sounds")
def list_elevenlabs_sounds():
    sounds = []
    for item in all_sounds():
        asset = checked_demo_asset(config.ELEVENLABS_DEMO_DIR, item["filename"])
        if asset is None:
            continue
        _, manifest = asset
        sounds.append(
            {
                "filename": item["filename"],
                "species": item["species"],
                "animal": item["animal"],
                "event": item["event"],
                "label": item["label"],
                "url": f"/elevenlabs/{item['filename']}",
                "provenance": manifest,
                "notice": SYNTHETIC_NOTICE,
            }
        )
    return {
        "status": "success",
        "mode": "prerecorded_synthetic_review_only",
        "total": len(sounds),
        "sounds": sounds,
    }


@app.get("/elevenlabs/{filename}")
def read_elevenlabs_sound(filename: str):
    asset = checked_demo_asset(config.ELEVENLABS_DEMO_DIR, filename)
    if asset is None:
        raise HTTPException(status_code=404, detail="Synthetic demo asset unavailable")
    content, _ = asset
    return Response(
        content,
        media_type="audio/mpeg",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )


# Serve demo audio files (pre-generated animal sounds for the demo flow)
if os.path.isdir(config.DEMO_AUDIO_DIR):
    app.mount(
        "/demo-audio", StaticFiles(directory=config.DEMO_AUDIO_DIR), name="demo-audio"
    )

if __name__ == "__main__":
    import uvicorn

    logger.info(f"Starting ZooLingo API in {config.ENVIRONMENT} mode")
    uvicorn.run(
        app,
        host=config.API_HOST,
        port=config.API_PORT,
        log_level=config.LOG_LEVEL.lower(),
    )
