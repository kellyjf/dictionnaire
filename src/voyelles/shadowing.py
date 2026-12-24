"""Pitch-preserving playback of existing 16-bit speech recordings."""
import numpy as np


def stretch(data, rate, channels, speed):
    """Overlap speech frames, aligning adjacent waveforms by local correlation."""
    if speed == 1:
        return data
    samples = np.frombuffer(data, '<i2').reshape(-1, channels).astype(np.float32)
    hop = round(.02*rate)
    search = round(.008*rate)
    length = round(len(samples)/speed)
    result = np.zeros((length + 2*hop, channels), dtype=np.float32)
    source = np.pad(samples, ((0, 2*hop), (0, 0)))
    result[:2*hop] = source[:2*hop]
    fade = (.5-.5*np.cos(np.linspace(0, np.pi, hop, dtype=np.float32)))[:, None]
    # Search at about 8 kHz, then refine the match at the original rate.
    step = max(1, rate//8000)
    for out in range(hop, length, hop):
        expected = round(out*speed)
        lo = max(0, expected-search)
        hi = min(len(samples), expected+search)
        overlap = result[out:out+hop]
        previous = overlap[::step, 0]
        window = source[lo:hi+hop:step, 0]
        power = np.r_[0., np.cumsum(window*window, dtype=np.float64)]
        energy = power[len(previous):]-power[:-len(previous)]
        similarity = 2*np.correlate(window, previous, 'valid')/(energy+previous@previous+1)
        similarity -= .02*np.abs(lo+np.arange(len(similarity))*step-expected)/search
        match = min(hi, lo+int(np.argmax(similarity))*step)
        if step > 1:
            a, b = max(lo, match-step+1), min(hi, match+step-1)
            match = a+int(np.argmax(np.correlate(source[a:b+hop,0], overlap[:,0], 'valid')))
        overlap += fade*(source[match:match+hop]-overlap)
        result[out+hop:out+2*hop] = source[match+hop:match+2*hop]
    return np.clip(result[:length], -32768, 32767).astype('<i2').tobytes()


def passage(fmt, data, trace, selection, span, speed):
    """Map chart time to the original recording, including its trimmed lead-in."""
    rate, channels = fmt.sampleRate(), fmt.channelCount()
    start, end = 0., trace.duration
    if selection:
        start, end = selection[0]*span, min(selection[1]*span, trace.duration)
        if end-start < .08:
            raise ValueError('Select at least 80 ms of speech on each track you want to play.')
        a, b = (round((trace.offset+t)*rate) for t in (start, end))
        frames = np.frombuffer(data, '<i2').reshape(-1, channels)[a:b].copy()
        n = min(round(.004*rate), len(frames)//2)
        if n:
            fade = np.linspace(0, 1, n)[:, None]
            frames[:n] = frames[:n]*fade
            frames[-n:] = frames[-n:]*fade[::-1]
        data = frames.tobytes()
    else:
        start = -trace.offset
    return stretch(data, rate, channels, speed), start
