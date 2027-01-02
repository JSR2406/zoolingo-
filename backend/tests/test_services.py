import pytest
import numpy as np
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.audio_processor import load_and_preprocess_audio
from services.ai_classifier import classifier, ANIMALS, EMOTIONS
from services.nlp_translator import translator


def test_audio_processor_invalid_file():
    """Test audio processor with invalid file"""
    result = load_and_preprocess_audio("nonexistent.wav")
    assert result is None


def test_classifier_returns_valid_output():
    """Test classifier returns valid animal and emotion"""
    # Create dummy features
    features = np.random.rand(13)

    result = classifier.predict(features)

    assert "animal" in result
    assert "emotion" in result
    assert "confidence" in result
    assert result["animal"] in ANIMALS
    assert result["emotion"] in EMOTIONS
    assert 0 <= result["confidence"] <= 1


def test_translator_valid_inputs():
    """Test translator with valid animal and emotion"""
    for animal in ANIMALS[:2]:  # Test first 2 animals
        for emotion in EMOTIONS[:2]:  # Test first 2 emotions
            result = translator.translate(animal, emotion)
            assert isinstance(result, str)
            assert len(result) > 0


def test_translator_invalid_inputs():
    """Test translator with invalid inputs"""
    result = translator.translate("InvalidAnimal", "InvalidEmotion")
    assert isinstance(result, str)
    assert len(result) > 0  # Should return default response


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ([0.8, 0.02, 0.05], "Dog"),  # fixture AudioSet Bark event
        ([0.2, 0.01, 0.8], None),  # weak animal vote plus non-animal noise
        ([0.8, 0.75, 0.0], None),  # ambiguous Bark versus Meow
        ([0.0, 0.0, 0.9], None),  # noise-only fixture
    ],
)
def test_yamnet_event_decision_with_synthetic_scores(scores, expected, monkeypatch):
    from services.yamnet_classifier import YAMNetAnimalClassifier

    class ScoreTensor:
        def numpy(self):
            return np.array([scores], dtype=np.float32)

    detector = YAMNetAnimalClassifier()
    detector._class_names = {0: "Bark", 1: "Meow", 2: "White noise"}
    detector._model = lambda wave: (ScoreTensor(), None, None)
    # Use a synthetic waveform only; no real recordings or pretrained model.
    monkeypatch.setattr(
        detector, "_load_audio", lambda path: np.ones(1600, dtype=np.float32) * 0.02
    )
    result = detector.classify("synthetic.wav")
    if expected is None:
        assert result is None
    else:
        assert result["animal"] == expected
        assert result["score_type"] == "uncalibrated_audio_event_score"
        assert result["confidence"] == pytest.approx(0.8)


def test_yamnet_requires_local_model(monkeypatch):
    from services.yamnet_classifier import YAMNetAnimalClassifier

    monkeypatch.delenv("YAMNET_MODEL_PATH", raising=False)
    detector = YAMNetAnimalClassifier()
    with pytest.raises(RuntimeError, match="Local YAMNet SavedModel not configured"):
        detector._ensure_model()


@pytest.mark.parametrize(
    "scores",
    [
        [0.8, 0.1],
        [],
        [[0.8, 0.1, 0.0]],
        [[1.2, 0.1]],
        [[0.8, -0.2]],
        [[0.8, float("nan")]],
        [[0.8, 0.1], [float("inf"), 0.1]],
    ],
)
def test_malformed_yamnet_output_abstains(scores, monkeypatch):
    from services.yamnet_classifier import YAMNetAnimalClassifier

    class ScoreTensor:
        def numpy(self):
            return np.array(scores)

    detector = YAMNetAnimalClassifier()
    detector._class_names = {0: "Bark", 1: "Meow"}
    detector._model = lambda wave: (ScoreTensor(), None, None)
    monkeypatch.setattr(
        detector, "_load_audio", lambda path: np.ones(1600, dtype=np.float32) * 0.02
    )
    assert detector.classify("synthetic.wav") is None


def test_yamnet_failure_abstains_without_logging_file(monkeypatch, caplog):
    from services.yamnet_classifier import YAMNetAnimalClassifier

    def unavailable(wave):
        raise RuntimeError("private-input-name.wav")

    detector = YAMNetAnimalClassifier()
    detector._class_names = {0: "Bark"}
    detector._model = unavailable
    monkeypatch.setattr(
        detector, "_load_audio", lambda path: np.ones(1600, dtype=np.float32) * 0.02
    )
    assert detector.classify("private-input-name.wav") is None
    assert "private-input-name.wav" not in caplog.text
