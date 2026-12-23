import json

from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split

from classifier import train

features, labels = load_digits(return_X_y=True)
train_x, test_x, train_y, test_y = train_test_split(features, labels, test_size=0.5, random_state=0)
print(json.dumps({"accuracy": train(train_x, train_y).score(test_x, test_y)}))
