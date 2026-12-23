"""A small stand-in for a research package."""

from sklearn.svm import SVC


def train(features, labels):
    return SVC().fit(features, labels)
