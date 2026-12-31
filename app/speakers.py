"""Who speaks when.

A voice print is taken from every short window of speech, so that brief interjections are not averaged away. The
windows are grouped by similarity, and each 0.1 s of the recording gets the best matching group. The voice prints stay
with the transcript, so the number of speakers can be changed later without transcribing again.
"""
import numpy as np

SR = 16000
WIN, HOP = 1.0, 0.3        # seconds
SAME = 0.6                 # windows further apart than this are not grouped (cosine distance)
CLOSE = 0.5                # groups more similar than this are one person
MOST = 5000                # windows used for grouping; longer recordings are sampled evenly


def unit(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def voice_prints(pcm, speech, model, threads, report):
    """speech: [(start, end)] in seconds. Returns window starts and one voice print per window."""
    import sherpa_onnx as s
    ex = s.SpeakerEmbeddingExtractor(s.SpeakerEmbeddingExtractorConfig(model=model, num_threads=threads))
    total = len(pcm) / SR
    talk = np.zeros(int(total * 10) + 12, bool)
    for a, b in speech:
        talk[int(a * 10):int(b * 10) + 1] = True
    starts = [t for t in np.arange(0, max(0.1, total - WIN), HOP) if talk[int(t * 10):int((t + WIN) * 10)].mean() >= 0.6]
    prints = []
    for i, t in enumerate(starts):
        st = ex.create_stream()
        st.accept_waveform(SR, pcm[int(t * SR):int((t + WIN) * SR)].astype(np.float32) / 32768)
        st.input_finished()
        prints.append(ex.compute(st))
        if i % 20 == 0:
            report(i / len(starts))
    if not prints:
        return np.zeros(0, np.float32), np.zeros((0, 1), np.float32)
    return np.array(starts, np.float32), unit(np.array(prints, np.float32))


def merge_tree(E):
    """Average-linkage clustering (nearest-neighbour chain). Returns [(i, j, distance)], closest first."""
    n = len(E)
    D = (1 - E @ E.T).astype(np.float32)
    np.fill_diagonal(D, np.inf)
    size, alive, out, chain = np.ones(n, np.float32), np.ones(n, bool), [], []
    while len(out) < n - 1:
        if not chain:
            chain = [int(alive.argmax())]
        while True:
            i = chain[-1]
            j = int(D[i].argmin())
            if len(chain) > 1 and D[i, chain[-2]] <= D[i, j]:
                j = chain[-2]
                break
            chain.append(j)
        chain = chain[:-2]
        out.append((i, j, float(D[i, j])))
        row = (D[i] * size[i] + D[j] * size[j]) / (size[i] + size[j])
        row[i] = row[j] = np.inf
        D[j, :] = D[:, j] = row
        D[i, :] = D[:, i] = np.inf
        size[j] += size[i]
        alive[i] = False
    return sorted(out, key=lambda m: m[2])


def cut_tree(tree, n, count=None, distance=None):
    parent = list(range(n))

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    left = n
    for i, j, d in tree:
        if count is not None and left <= count or distance is not None and d > distance:
            break
        parent[root(i)] = root(j)
        left -= 1
    return np.unique([root(a) for a in range(n)], return_inverse=True)[1]


def find_voices(E, want):
    """One typical voice print per speaker. want = 0: decide how many there are."""
    if len(E) > MOST:
        E = E[np.linspace(0, len(E) - 1, MOST).astype(int)]
    n = len(E)
    small = max(5, int(0.004 * n))            # smaller groups are noise or several people at once
    if n < 2 * small:
        return unit(E.mean(0, keepdims=True))
    tree = merge_tree(E)
    if want:
        for c in range(want, min(n, want + 25) + 1):
            label = cut_tree(tree, n, count=c)
            count = np.bincount(label)
            if (count >= small).sum() >= want:
                break
        else:
            label = cut_tree(tree, n, count=want)
            count = np.bincount(label)
        return unit(np.array([E[label == k].mean(0) for k in np.argsort(-count, kind="stable")[:want]]))
    label = cut_tree(tree, n, distance=SAME)
    count = np.bincount(label)
    keep = [k for k in np.argsort(-count, kind="stable") if count[k] >= small] or [int(count.argmax())]
    C = [E[label == k].sum(0) for k in keep]
    while len(C) > 1:
        U = unit(np.array(C))
        S = U @ U.T - 2 * np.eye(len(C))
        i, j = np.unravel_index(S.argmax(), S.shape)
        if S[i, j] < CLOSE:
            break
        C[i] = C[i] + C[j]
        C.pop(j)
    return unit(np.array(C))


def timeline(starts, E, want, seconds):
    """Speaker number for every 0.1 s."""
    n = int(seconds * 10) + 2
    if want == 1 or len(E) == 0:
        return np.zeros(n, int)
    C = find_voices(E, want)
    if len(C) == 1:
        return np.zeros(n, int)
    for _ in range(3):                        # sharpen the typical voices with the windows that clearly belong to them
        S = E @ C.T
        best, top = S.argmax(1), np.sort(S, 1)
        clear = top[:, -1] - top[:, -2] > 0.08
        C = unit(np.array([E[(best == k) & clear].mean(0) if ((best == k) & clear).sum() > 2 else C[k] for k in range(len(C))]))
    S, K = E @ C.T, len(C)
    score, weight, w = np.zeros((n, K)), np.full((n, 1), 1e-6), np.hanning(int(WIN * 10) + 2)[1:-1]
    for i, t in enumerate(starts):
        a = int(round(t * 10))
        b = min(n, a + len(w))
        score[a:b] += w[:b - a, None] * S[i]
        weight[a:b, 0] += w[:b - a]
    score /= weight
    # best path: changing the speaker costs a little, so single doubtful moments do not flip it
    V, back = score[0].copy(), np.zeros((n, K), int)
    for i in range(1, n):
        k = int(V.argmax())
        change = V[k] - 0.6
        back[i] = np.where(V >= change, np.arange(K), k)
        V = np.maximum(V, change) + score[i]
    path = np.zeros(n, int)
    path[-1] = V.argmax()
    for i in range(n - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    return path


def by_speaker(text, times, line):
    """[(start, end, speaker)] as positions in the text. times: absolute time of each character, plus the end."""
    n = len(text)
    who = [int(line[min(len(line) - 1, int((times[i] + times[i + 1]) * 5))]) for i in range(n)]
    runs = []
    for i, k in enumerate(who):
        if runs and runs[-1][2] == k:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1, k])

    def letters(a, b):
        return sum(c.isalnum() for c in text[a:b])
    while len(runs) > 1:                      # runs too short to be trusted join the longer neighbour
        i = min(range(len(runs)), key=lambda q: times[runs[q][1]] - times[runs[q][0]])
        a, b, _ = runs[i]
        if times[b] - times[a] >= 0.5 and letters(a, b) >= 2:
            break
        near = [q for q in (i - 1, i + 1) if 0 <= q < len(runs)]
        q = max(near, key=lambda q: runs[q][1] - runs[q][0])
        runs[i][2] = runs[q][2]
        joined = []
        for r in runs:
            if joined and joined[-1][2] == r[2]:
                joined[-1][1] = r[1]
            else:
                joined.append(r)
        runs = joined
    for x, y in zip(runs, runs[1:]):          # move a change to a punctuation mark if there is one close by
        spots = [p for p in range(max(x[0] + 1, x[1] - 5), min(y[1], x[1] + 6))
                 if not text[p - 1].isalnum() and text[p].isalnum() and letters(min(p, x[1]), max(p, x[1])) <= 3]
        if spots:
            x[1] = y[0] = min(spots, key=lambda p: abs(p - x[1]))
        else:                                 # never inside a Latin word
            p = x[1]
            while p < y[1] - 1 and text[p - 1].isascii() and text[p - 1].isalnum() and text[p].isascii() and text[p].isalnum():
                p += 1
            x[1] = y[0] = p
    return [tuple(r) for r in runs if letters(r[0], r[1])]
