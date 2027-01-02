# ZooLingo 🐾 - Voice Agent for Animals

**Built for Techfest, IIT Bombay | SARVAM AI Voice + LLM Hackathon**

[![CI/CD](https://github.com/JSR2406/zoolingo-/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/JSR2406/zoolingo-/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue.svg)](https://www.docker.com/)
[![Review Candidate](https://img.shields.io/badge/Review-Candidate-yellow.svg)](https://github.com/JSR2406/zoolingo-/pulls)

**Live Demo:** [https://zoolingo-deploy.vercel.app](https://zoolingo-deploy.vercel.app)

ZooLingo is a **experimental** voice-first prototype for observable animal-associated acoustic events and bilingual illustrative descriptions; not language translation, emotion inference, intent assessment or veterinary diagnosis.

## 🎯 Key Differentiators (vs PettiChat, MeowTalk)

| Feature | ZooLingo | PettiChat | MeowTalk |
|---------|----------|-----------|----------|
| Hardware | ❌ None required | $120 collar | ❌ None required |
| Price | Free | $120 + subscription | $2.99/month |
| Languages | Hindi + English | English only | English only |
| Open Source | ✅ Yes | ❌ No | ❌ No |
| Indian Languages | ✅ SARVAM Samvaad | ❌ No | ❌ No |
| **Honest ML** | ✅ Deterministic + ONNX | ❌ Black-box random | ❌ Black-box random |
| **Confidence Gate** | ✅ Abstains below threshold | ❌ Always guesses | ❌ Always guesses |

## 🚀 Features

### Core Functionality
- **Real-time Audio Processing**: Captures and analyzes animal sounds (WAV, MP3, OGG, FLAC, M4A, WebM)
- **Deterministic Animal Classification**: Spectral-feature analysis distinguishes Dog vs Cat vs 13+ other animals
- **Audio Event Description**: Describes a possible known audio event; no claimed emotion, intent or health assessment.
- **Bilingual Description**: Deterministic Hindi/English descriptions of audio events.
- **Legacy LLM Adapter**: Retained in source; not used to infer animal intent in reviewed audio/demo endpoints.
- **Lifelike Voice Response**: SARVAM Bulbul v3 TTS (primary) with Murf fallback
- **Uncertainty Gate**: Rejects unreadable, short or quiet audio and abstains when the local model is unavailable, its event score is below 0.5, or the two top animal votes differ by less than 0.1. These are conservative prototype thresholds, not calibrated confidence.
- **Uncertainty**: No measured emotion probabilities; local event score is uncalibrated.

### Supported Languages
- 🇮🇳 **हिंदी (Hindi)** - Native Hindi TTS + LLM translation via SARVAM
- 🇬🇧 **English** - English TTS + LLM translation via SARVAM
- 🚀 **More coming soon**: Tamil, Bengali, Marathi, Gujarati, Telugu, Kannada, Malayalam, Punjabi, Odia, Assamese, Urdu, Sanskrit

### Infrastructure
- **Backend**: FastAPI + locally provisioned YAMNet (optional inference runtime) + SARVAM TTS
- **Database**: Supabase (PostgreSQL) for pet profiles, healthcare records, care schedules
- **Deployment**: Render (backend) + Vercel (frontend)
- **CI/CD**: GitHub Actions — tests, linting, multi-arch Docker, Vercel deploy

### Voices (SARVAM Bulbul v3)
| Language | Voices | Default |
| -------- | ------ | ------- |
| hi-IN | `shubh`, `ritu`, `tanya` | `shubh` |
| en-IN | `neha`, `rohan` | `neha` |

### ElevenLabs synthetic demo review

Twelve operator-generated sound-effect prompts describe observable dog/cat acoustic events. The public endpoint serves only pre-generated MP3 assets with matching synthetic v3 provenance, never generating audio or treating it as real animal data. Existing unverified/legacy WAV files are not exposed by this endpoint. Run the generator without flags to preview its estimated credit cost; execution requires separate explicit approval, configuration and credit cap. [Pilot architecture, safety and data plan](docs/VOICE-PILOT-READINESS.md).

## 🛠️ Tech Stack

### Backend
- **Framework**: Python 3.11, FastAPI
- **Audio Processing**: librosa feature extraction (195-dim feature vector)
- **ML/AI**: Optional locally provisioned YAMNet AudioSet model; no synthetic predictions for uploaded audio
- **TTS**: SARVAM Bulbul v3 (primary), Murf Falcon (fallback)
- **LLM**: SARVAM Sarvam-105B (translation)
- **ASR**: Deepgram SDK (optional)
- **Model Export**: Keras H5 → ONNX via `backend/export_model.py`

### Frontend
- **Framework**: React 18, Vite
- **Styling**: Tailwind CSS
- **Animations**: Framer Motion
- **Icons**: Lucide React

### Infrastructure
- **Containerization**: Docker, Docker Compose
- **Web Server**: Nginx (frontend), Uvicorn (backend)
- **CI/CD**: GitHub Actions
- **Testing**: Pytest, Coverage

## 📦 Quick Start

### Prerequisites
- Docker & Docker Compose
- API Keys for SARVAM (required) and Murf (optional)

### Installation
```bash
# Clone the repository
git clone https://github.com/JSR2406/zoolingo-.git
cd zoolingo

# Setup Environment Variables
cp backend/.env.example backend/.env
nano backend/.env   # Add your SARVAM_API_KEY

# Run with Docker
docker-compose up --build -d

# Verify deployment
curl http://localhost:8000/health
```

Access:
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health

## 🧪 Testing
```bash
cd backend
pytest tests/ -v          # All tests
pytest tests/ -v --cov=.  # With coverage
python train_eval.py      # Train + evaluate ML model
python test_voice_matrix.py --report "demo/voice_matrix_report.md"  # Voice quality matrix
```

## 🚀 Production Deployment

### Quick Deploy (Docker Compose)
```bash
docker-compose up --build -d
curl http://localhost:8000/health
```

### Cloud Deployment
See [DEPLOYMENT.md](docs/DEPLOYMENT.md) for AWS ECS, Google Cloud Run, Azure, Kubernetes.

### Vercel (frontend)
The frontend deploys automatically via Vercel CI/CD to: https://zoolingo-deploy.vercel.app

## 🏆 Hackathon Compliance
- ✅ SARVAM Bulbul v3 TTS (Hindi + English)
- ✅ SARVAM-105B LLM translation
- ✅ Deterministic ML (no random predictions)
- ✅ Confidence gate (abstains below threshold)
- ✅ No mandatory collar or hardware
- ✅ No offline mode — cloud-based only

## 🔒 Security
- Environment-based configuration
- Input validation, file size limits, CORS configuration
- Non-root Docker containers
- No hardcoded secrets

## 🤝 Contributing
1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open Pull Request

## 📄 License
MIT License

## 👥 Team
Built with ❤️ for Techfest IIT Bombay

## 🙏 Acknowledgments
- **SARVAM AI** for Bulbul v3 TTS & Sarvam-105B LLM
- **Murf AI** for Falcon TTS fallback
- **IIT Bombay** for hosting the hackathon
- Open source community

## Engineering review

| Implementation area | Code or documentation |
| --- | --- |
| Audio processing and provider adapters | [`backend`](backend) |
| Voice-first web experience | [`frontend`](frontend) |
| Repository component map | [`PROJECT-MAP.md`](PROJECT-MAP.md) |
| Verification notes | [`AUDIT_CHECKLIST.md`](AUDIT_CHECKLIST.md) |
| Data/model pipeline configuration | [`dvc.yaml`](dvc.yaml) |

Treat audio labels and generated text as experimental interpretations, not validated translations of animal language. Use consented or public test audio and evaluate classifier and fallback behavior separately.

For code review, open a scoped [issue](https://github.com/JSR2406/zoolingo-/issues) or [pull request](https://github.com/JSR2406/zoolingo-/pulls) with a reproducible case and the relevant verification result.

### Offline core testing and model provenance

Core CI uses synthetic WAVs and injected model/TTS results only; provider calls are blocked. It does not download or evaluate model weights. For inference, a separately reviewed and licensed local YAMNet-compatible SavedModel must be provisioned explicitly with `YAMNET_MODEL_PATH` (filesystem directory) and the bundled class map. The application refuses to load a remote model URL or absent artifact. Model identity and event scores are not independently calibrated or validated. Scripted demo responses carry no confidence score; invalid/unknown audio consumes no conversion and generates no speech. The heuristic classifier source remains for development, not as a live uploaded-audio fallback.

A held-out, consented and licensed audio corpus, class-wise metrics, unknown/noise testing, latency and model artifact hash/license validation remain required before production inference claims.
