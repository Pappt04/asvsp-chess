"""The move a person of a given rating would most likely play: the Maia-3 model (CSSLab, University of Toronto).

This is not a rating of the best move. The model is downloaded when the image is built (Dockerfile) and is not part of this repository.
Batch processing uses this module too (spark/jobs/time_trouble.py).
"""
import chess
import numpy as np
import onnxruntime

MODEL = "/model/maia3.onnx"
session = None


def load(threads=2):
    global session
    options = onnxruntime.SessionOptions()
    # a higher level changes the memory layout and crashes the process with this model (tried from 1.23 to 1.32)
    options.graph_optimization_level = onnxruntime.GraphOptimizationLevel.ORT_ENABLE_EXTENDED
    options.intra_op_num_threads = threads
    session = onnxruntime.InferenceSession(MODEL, options, providers=["CPUExecutionProvider"])


def index(move, flip):
    """Index of the move in the model output. The model always looks from White's side, so the board is mirrored for Black."""
    start, end = (move.from_square ^ 56, move.to_square ^ 56) if flip else (move.from_square, move.to_square)
    if move.promotion:
        return 4096 + 4 * (8 * chess.square_file(start) + chess.square_file(end)) + (5 - move.promotion)
    return 64 * start + end


def tokens(board):
    result = np.zeros((64, 12), np.float32)
    for square, piece in (board if board.turn else board.mirror()).piece_map().items():
        result[square, piece.piece_type - 1 + (0 if piece.color else 6)] = 1
    return result


def predict(board, elo, opponent_elo):
    """[(move, probability in %)], most likely first."""
    legal = list(board.legal_moves)
    if not legal:
        return []
    scores = session.run(["logits_move"], {"tokens": tokens(board)[None], "elo_self": np.array([elo], np.float32),
                                           "elo_oppo": np.array([opponent_elo], np.float32)})[0][0]
    scores = scores[[index(move, not board.turn) for move in legal]]
    chances = np.exp(scores - scores.max())
    chances *= 100 / chances.sum()
    return sorted(((move, float(chance)) for move, chance in zip(legal, chances)), key=lambda pair: -pair[1])
