"""apex-classifier 自定义异常类。"""

from __future__ import annotations


class ClassifierError(Exception):
    """归类引擎异常基类。"""


class ClassificationError(ClassifierError):
    """分类失败。"""


class AICalibrationError(ClassifierError):
    """AI 校准失败。"""
