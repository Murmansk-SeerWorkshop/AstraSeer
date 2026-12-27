"""Small deterministic multinomial fit for game-weighted outcome observations."""

# Half a game per class keeps an unobserved draw finite. Inputs are bounded
# features, so a fixed ridge of .01 shrinks weak directions even for collinear
# columns. Both are preset regularizers, not estimates from held-out outcomes.
PSEUDOCOUNT = .5
L2 = .01


def _samples(x, y, w):
    import numpy as np

    # A mixed Python list of bool and int is silently promoted to integer.
    if isinstance(y, (list, tuple)) and any(isinstance(v, (bool, np.bool_)) for v in y):
        raise ValueError('结局只允许整数 0/1/2')
    x, y, w = map(np.asarray, (x, y, w))
    if (x.ndim != 2 or not x.size or x.dtype.kind not in 'iuf'
            or y.shape != (len(x),) or y.dtype.kind not in 'iu'
            or w.shape != y.shape or w.dtype.kind not in 'iuf'
            or (y < 0).any() or (y > 2).any()):
        raise ValueError('需要非空二维特征、对应的整数结局 0/1/2 和一维数值权重')
    with np.errstate(over='ignore'):
        x = x.astype(np.float64, copy=False)
        w = w.astype(np.float64, copy=False)
        if not np.isfinite(w).all() or not np.all(w > 0):
            raise ValueError('权重须为有限正数')
        mass = w.sum()
    if (not np.isfinite(x).all() or not np.all(x[:, 0] == 1)
            or np.max(np.abs(x)) > np.sqrt(np.finfo(np.float64).max) or not np.isfinite(mass)):
        raise ValueError('特征及其平方和权重总和必须有限，首列应恒为 1')
    # Spread the pseudocount across rows by game weight. Splitting a row into
    # several identical observations with the same total mass has no effect.
    share = PSEUDOCOUNT/(mass+3*PSEUDOCOUNT)
    target = np.eye(3)[y]*(1-3*share) + share
    return x, target, w/mass


def fit(x, y, w):
    """Return float64 (d, 3) coefficients in loss/draw/win order for x @ coef.

    The first column must be ones. Each game contributes one unit of weight
    across both viewpoints combined. Minimize weighted mean cross entropy
    plus L2/2 times the squared norm of the centered non-intercept coefficients.
    """
    import numpy as np

    x, target, weight = _samples(x, y, w)
    n, d = x.shape
    # Solve in two logit differences relative to the last class. Centering all
    # three coefficients gives the same softmax and a class-symmetric penalty.
    center = np.eye(2) - 1/3
    theta = np.zeros((2, d))
    log_prior = np.log(weight @ target)
    theta[:, 0] = log_prior[:2] - log_prior[2]

    def evaluate(beta):
        z = np.zeros((n, 3))
        z[:, :2] = x @ beta.T
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        sums = p.sum(axis=1, keepdims=True)
        logp = z - np.log(sums)
        error = -weight @ (target*logp).sum(axis=1)
        slopes = beta[:, 1:]
        penalty = .5*L2*np.sum(slopes*(center @ slopes))
        return error+penalty, p[:, :2]/sums

    def block(covariance, penalty):
        h = x.T @ (x*(weight*covariance)[:, None])
        h.flat[d+1::d+1] += L2*penalty  # Leave the intercept unpenalized.
        return h

    loss, p = evaluate(theta)
    for _ in range(50):
        gradient = ((p-target[:, :2])*weight[:, None]).T @ x
        gradient[:, 1:] += L2*(center @ theta[:, 1:])
        if np.max(np.abs(gradient)) < 1e-10:
            break
        a, b = p.T
        aa = block(a*(1-a), center[0, 0])
        ab = block(-a*b, center[0, 1])
        bb = block(b*(1-b), center[1, 1])
        hessian = np.block([[aa, ab], [ab.T, bb]])
        step = np.linalg.solve(hessian, gradient.ravel()).reshape(2, d)
        decrement = (gradient*step).sum()
        if decrement < 1e-16:
            break
        # Damped Newton. Backtrack when a full step overshoots on rare classes.
        rate = 1.
        for _ in range(40):
            candidate = theta - rate*step
            value, next_p = evaluate(candidate)
            if value <= loss - 1e-4*rate*decrement:
                theta, loss, p = candidate, value, next_p
                break
            rate *= .5
        else:
            raise RuntimeError('结局拟合未找到下降步长')
    else:
        raise RuntimeError('结局拟合未收敛')
    coef = np.column_stack((theta.T, np.zeros(d)))
    return coef - coef.mean(axis=1, keepdims=True)
