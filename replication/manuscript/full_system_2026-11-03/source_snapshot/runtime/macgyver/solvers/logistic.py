"""Small linear scorer with stored weights, so fitted solvers run without numpy."""
import math


def sigmoid(x):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, x))))


def logit(p):
    p = min(1 - 1e-5, max(1e-5, p))
    return math.log(p / (1 - p))


def score(params, features):
    """params: {names, mean, std, coef, intercept}; missing features use the mean."""
    total = params["intercept"]
    for name, mean, std, coef in zip(params["names"], params["mean"], params["std"], params["coef"]):
        total += coef * ((features.get(name, mean) - mean) / (std or 1.0))
    return sigmoid(total)


def calibrate(params, p):
    return sigmoid(params["a"] + params["b"] * logit(p))
