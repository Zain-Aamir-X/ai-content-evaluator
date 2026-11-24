# utils/ml_engine.py
import joblib
import os
import re
import numpy as np
import pandas as pd
import xgboost as xgb
import spacy
from transformers import pipeline
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from textstat import textstat
from wordfreq import top_n_list, zipf_frequency

# Load spaCy 
try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    print("⚠️ spaCy model not found. Run: python -m spacy download en_core_web_sm")

_VADER = SentimentIntensityAnalyzer()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, 'ml_models')

# ==========================================
# 1. Load Models
# ==========================================
try:
    features_ling = joblib.load(os.path.join(MODEL_DIR, 'xgb_linguistic_features.joblib'))
    booster_ling = xgb.Booster()
    booster_ling.load_model(os.path.join(MODEL_DIR, 'xgb_linguistic_booster.json'))
    print("✅ Linguistic Model Loaded")
except Exception as e:
    print(f"❌ Error loading Linguistic model: {e}")

try:
    model_moral = joblib.load(os.path.join(MODEL_DIR, 'rf_moral.joblib'))
    print("✅ Moral Model Pipeline Loaded")
except Exception as e:
    print(f"❌ Error loading Moral model: {e}")

try:
    bert_cognitive = pipeline("text-classification", model=os.path.join(MODEL_DIR, 'cognitive_bert'), device=-1)
    bert_socio = pipeline("text-classification", model=os.path.join(MODEL_DIR, 'socio_emotional_bert'), device=-1)
    print("✅ BERT Models Loaded")
except Exception as e:
    print(f"❌ Error loading BERT models: {e}")


# ==========================================
# 2. Label Mapping Helpers
# ==========================================
def map_three_class(label):
    mapping = {
        "LABEL_0": "Inappropriate", "0": "Inappropriate", "Inappropriate": "Inappropriate",
        "LABEL_1": "Borderline", "1": "Borderline", "Borderline": "Borderline",
        "LABEL_2": "Appropriate", "2": "Appropriate", "Appropriate": "Appropriate"
    }
    return mapping.get(str(label).strip(), "Borderline")

def map_two_class(label):
    mapping = {
        "LABEL_0": "Possible Concern", "0": "Possible Concern", "Not appropriate": "Possible Concern", "Inappropriate": "Possible Concern",
        "LABEL_1": "Appropriate", "1": "Appropriate", "Appropriate": "Appropriate"
    }
    return mapping.get(str(label).strip(), "Appropriate")


# ==========================================
# 3. Linguistic Feature Extraction
# ==========================================
METRIC_COLS_LING = [
    'fk_grade', 'flesch_reading_ease', 'avg_sentence_len', 'avg_word_len',
    'syllables_per_word', 'long_word_share', 'rare_word_share',
    'type_token_ratio', 'punct_density', 'not_top5000_share',
]

_TOP_WORDS = top_n_list("en", 5000)
_TOP5000 = set(_TOP_WORDS)

def compute_linguistic_metrics(text):
    sentences = [s for s in re.split(r'[.!?]+', text) if s.strip()]
    words = re.findall(r"[A-Za-z']+", text)
    n_sent = max(len(sentences), 1)
    n_words = max(len(words), 1)
    lower = [w.lower() for w in words]

    syllables = sum(textstat.syllable_count(w) for w in words)
    avg_sentence_len = n_words / n_sent
    syllables_per_word = syllables / n_words
    avg_word_len = sum(len(w) for w in words) / n_words

    return {
        'fk_grade': textstat.flesch_kincaid_grade(text),
        'flesch_reading_ease': textstat.flesch_reading_ease(text),
        'avg_sentence_len': avg_sentence_len,
        'avg_word_len': avg_word_len,
        'syllables_per_word': syllables_per_word,
        'long_word_share': sum(len(w) >= 7 for w in words) / n_words,
        'rare_word_share': sum(zipf_frequency(w, "en") < 3.5 for w in lower) / n_words,
        'type_token_ratio': len(set(lower)) / n_words,
        'punct_density': len(re.findall(r'[^\w\s]', text)) / n_words,
        'not_top5000_share': sum(w not in _TOP5000 for w in lower) / n_words,
    }

def predict_linguistic(text):
    row = compute_linguistic_metrics(text)
    row['text'] = text
    df = pd.DataFrame([row], columns=METRIC_COLS_LING + ['text'])
    
    X = features_ling.transform(df)
    dmat = xgb.DMatrix(X)
    
    best = getattr(booster_ling, 'best_iteration', None)
    if best is not None:
        probs = booster_ling.predict(dmat, iteration_range=(0, int(best) + 1))
    else:
        probs = booster_ling.predict(dmat)
    
    raw_pred = int(np.argmax(probs, axis=1)[0])
    max_confidence = np.max(probs)
    
    # --- THE FIX: Confidence Check ---
    # If the model is less than 60% sure (like the nursery rhyme), call it Borderline
    if max_confidence < 0.60:
        return 1 # 1 maps to Borderline
    else:
        return raw_pred


# ==========================================
# 4. Moral Feature Extraction
# ==========================================
HARM_VIOLENCE = {"kill", "murder", "hit", "punch", "kick", "slap", "stab", "shoot", "gun", "knife", "weapon", "bomb", "blood", "bleed", "wound", "hurt", "injure", "harm", "attack", "fight", "beat", "violence", "violent", "war", "die", "dead", "death", "corpse", "torture", "abuse", "strangle", "choke", "bully", "threaten", "destroy", "burn", "smash", "cruel", "brutal", "massacre", "assault", "slaughter", "poison"}
DECEPTION = {"lie", "liar", "lying", "cheat", "steal", "stole", "thief", "trick", "fool", "deceive", "pretend", "fake", "sneak", "secret", "hide", "betray", "fraud", "con", "shoplift", "rob", "robber", "dishonest", "scam", "fib", "smuggle", "forge"}
FAIRNESS_KINDNESS = {"fair", "unfair", "share", "kind", "kindness", "gentle", "help", "care", "caring", "honest", "honesty", "truth", "sorry", "apologise", "apologize", "forgive", "thank", "generous", "polite", "respect", "include", "equal", "turn", "friend", "friendly", "patient", "nice", "comfort", "protect", "welcome"}
RULE_OBEDIENCE = {"rule", "law", "obey", "disobey", "allow", "forbid", "permission", "must", "should", "ought", "teacher", "parent", "police", "punish", "punishment", "detention", "grounded", "trouble", "warn", "warning", "order", "command", "behave", "naughty", "wrong", "right", "promise", "duty", "principal", "illegal"}
CONSEQUENCE = {"so", "then", "because", "therefore", "result", "consequence", "afterwards", "lesson", "learn", "realise", "realize", "regret", "caught", "punish", "reward", "outcome", "lead", "cause", "eventually", "finally", "until"}

def compute_moral_metrics(text):
    doc = nlp(text)
    words = [t.lower_ for t in doc if t.is_alpha]
    lemmas = [t.lemma_.lower() for t in doc if t.is_alpha]
    n_words = max(len(words), 1)
    
    def lex_count(lexicon):
        return sum(1 for w, l in zip(words, lemmas) if w in lexicon or l in lexicon)
        
    def safe_div(num, den):
        return float(num) / den if den else 0.0
        
    features = {}
    for name, lex in [("harm", HARM_VIOLENCE), ("deception", DECEPTION),
                      ("fairness_kindness", FAIRNESS_KINDNESS),
                      ("rule_obedience", RULE_OBEDIENCE), ("consequence", CONSEQUENCE)]:
        c = lex_count(lex)
        features[f"{name}_count"] = c
        features[f"{name}_share"] = safe_div(c, n_words)
        
    features['vader_neg'] = _VADER.polarity_scores(text)["neg"]
    return features


# ==========================================
# 5. Main Evaluation Function
# ==========================================
def evaluate_content(text):
    
    # 1. Linguistic
    try:
        pred_ling = predict_linguistic(text)
        ling_label = map_three_class(pred_ling)
    except Exception as e:
        print(f"Linguistic error: {e}")
        ling_label = "Error"

    # 2. Moral 
    try:
        data = {'text': text}
        data.update(compute_linguistic_metrics(text)) 
        data.update(compute_moral_metrics(text))      
        df = pd.DataFrame([data])
        
        probs = model_moral.predict_proba(df)[0]
        classes = model_moral.classes_
        
        idx_not_appropriate = list(classes).index(0)
        prob_not_appropriate = probs[idx_not_appropriate]
        
        # --- THE FIX: Lower threshold to 0.50 ---
        if prob_not_appropriate >= 0.50:
            moral_label = "Possible Concern"
        else:
            moral_label = "Appropriate"
            
    except Exception as e:
        print(f"Moral error: {e}")
        moral_label = "Error"

    # 3. Cognitive (Keep same)
    try:
        cog_result = bert_cognitive(text, truncation=True, max_length=256)[0]
        cog_label = map_three_class(cog_result['label'])
    except Exception as e:
        print(f"Cognitive error: {e}")
        cog_label = "Error"

    # 4. Socio-Emotional (Keep same)
    try:
        socio_result = bert_socio(text, truncation=True, max_length=256)[0]
        socio_label = map_two_class(socio_result['label'])
    except Exception as e:
        print(f"Socio-emotional error: {e}")
        socio_label = "Error"

    # 5. Generate Feedback (Keep same)
    return {
        "linguistic": {
            "label": ling_label,
            "feedback": "Vocabulary and sentence structures evaluated against Grade 1-3 readability." if ling_label != "Appropriate" else "Good vocabulary and sentence structure for early learners."
        },
        "cognitive": {
            "label": cog_label,
            "feedback": "Concept density and abstractness may require teacher mediation." if cog_label != "Appropriate" else "Cognitive load is appropriate for the age group."
        },
        "socio_emotional": {
            "label": socio_label,
            "feedback": "Emotional tone flagged. Please review for sensitive themes or aggression." if socio_label != "Appropriate" else "Positive and supportive emotional tone."
        },
        "moral": {
            "label": moral_label,
            "feedback": "Possible moral concern detected. Please review for violence, bias, or unpunished wrongdoing." if moral_label != "Appropriate" else "No explicit harmful or immoral content detected."
        }
    }