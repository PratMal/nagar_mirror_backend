"""
Complaint classifier using sentence embeddings + logistic regression.
Classifies complaints into categories: drainage, roads, electricity, waste, health, encroachment, safety, civic.
"""
from __future__ import annotations

import logging
from functools import lru_cache

import numpy as np

logger = logging.getLogger(__name__)

# Lazy load heavy dependencies
_model = None
_classifier = None


def _get_embedding_model():
    """Lazy load sentence transformer model."""
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
            logger.info("Loaded sentence transformer model")
        except ImportError:
            logger.warning("sentence-transformers not installed, using fallback classifier")
    return _model


def _get_classifier():
    """Lazy load and train the classifier."""
    global _classifier
    if _classifier is None:
        model = _get_embedding_model()
        if model is None:
            return None
        
        from sklearn.linear_model import LogisticRegression
        
        # Training data - bilingual examples for each category
        training_data = [
            # Drainage
            ("naali band hai paani aa raha hai", "drainage"),
            ("drain blocked water coming", "drainage"),
            ("storm drain overflowing", "drainage"),
            ("gutter clogged causing flooding", "drainage"),
            ("sewage backup in street", "drainage"),
            ("nala mein kachra jam", "drainage"),
            
            # Roads
            ("pothole on road near school", "roads"),
            ("sadak mein gadda hai", "roads"),
            ("road surface damaged", "roads"),
            ("footpath broken", "roads"),
            ("road divider missing", "roads"),
            ("speed breaker too high", "roads"),
            
            # Electricity
            ("bijli nahi hai 3 din se", "electricity"),
            ("power cut since morning", "electricity"),
            ("street light not working", "electricity"),
            ("exposed wire dangerous", "electricity"),
            ("transformer sparking at night", "electricity"),
            ("meter problem bill wrong", "electricity"),
            
            # Waste
            ("kachra nahi utha 5 din se", "waste"),
            ("garbage not collected", "waste"),
            ("dustbin overflowing", "waste"),
            ("debris dumped on road", "waste"),
            ("construction waste blocking path", "waste"),
            ("dead animal on street", "waste"),
            
            # Health
            ("mosquito breeding in water", "health"),
            ("stagnant water causing disease", "health"),
            ("unhygienic food stall", "health"),
            ("hospital waste dumped", "health"),
            ("rats in neighborhood", "health"),
            ("dengue cases increasing", "health"),
            
            # Encroachment
            ("illegal construction blocking road", "encroachment"),
            ("hawker blocking footpath", "encroachment"),
            ("shop extending into pavement", "encroachment"),
            ("parking on footpath", "encroachment"),
            ("illegal banner blocking view", "encroachment"),
            ("kabza on government land", "encroachment"),
            
            # Safety
            ("eve teasing near bus stop", "safety"),
            ("dark street unsafe at night", "safety"),
            ("no police patrol in area", "safety"),
            ("stray dogs attacking", "safety"),
            ("construction site unsafe", "safety"),
            ("gas leak smell dangerous", "safety"),
            
            # Civic
            ("park not maintained", "civic"),
            ("public toilet dirty", "civic"),
            ("water supply irregular", "civic"),
            ("bus stop shelter damaged", "civic"),
            ("community hall booking issue", "civic"),
            ("birth certificate delay", "civic"),
        ]
        
        texts = [t[0] for t in training_data]
        labels = [t[1] for t in training_data]
        
        embeddings = model.encode(texts)
        _classifier = LogisticRegression(max_iter=500)
        _classifier.fit(embeddings, labels)
        logger.info("Trained complaint classifier")
    
    return _classifier


def classify_complaint(text: str) -> dict:
    """
    Classify a complaint text into a category.
    
    Returns:
        {"type": str, "confidence": float}
    """
    model = _get_embedding_model()
    classifier = _get_classifier()
    
    if model is None or classifier is None:
        # Fallback: keyword-based classification
        return _keyword_classify(text)
    
    embedding = model.encode([text])
    label = classifier.predict(embedding)[0]
    confidence = float(classifier.predict_proba(embedding).max())
    
    return {"type": label, "confidence": confidence}


def _keyword_classify(text: str) -> dict:
    """Fallback keyword-based classifier when ML models unavailable."""
    text_lower = text.lower()
    
    keywords = {
        "drainage": ["drain", "naali", "nala", "sewer", "flood", "overflow", "clog"],
        "roads": ["road", "pothole", "sadak", "gadda", "footpath", "divider"],
        "electricity": ["bijli", "power", "light", "wire", "transformer", "meter"],
        "waste": ["kachra", "garbage", "dustbin", "debris", "waste", "dump"],
        "health": ["mosquito", "disease", "unhygienic", "hospital", "dengue", "rats"],
        "encroachment": ["encroach", "illegal", "hawker", "blocking", "kabza"],
        "safety": ["unsafe", "danger", "police", "attack", "dark", "eve teas"],
    }
    
    for category, words in keywords.items():
        if any(word in text_lower for word in words):
            return {"type": category, "confidence": 0.6}
    
    return {"type": "civic", "confidence": 0.4}
