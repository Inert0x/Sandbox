"""
Chess plugin example.
"""

from __future__ import annotations


INITIAL_PIECES = [
    {"id": "bR1", "pieceType": "rook", "color": "black", "col": 0, "row": 0},
    {"id": "bN1", "pieceType": "knight", "color": "black", "col": 1, "row": 0},
    {"id": "bB1", "pieceType": "bishop", "color": "black", "col": 2, "row": 0},
    {"id": "bQ", "pieceType": "queen", "color": "black", "col": 3, "row": 0},
    {"id": "bK", "pieceType": "king", "color": "black", "col": 4, "row": 0},
    {"id": "bB2", "pieceType": "bishop", "color": "black", "col": 5, "row": 0},
    {"id": "bN2", "pieceType": "knight", "color": "black", "col": 6, "row": 0},
    {"id": "bR2", "pieceType": "rook", "color": "black", "col": 7, "row": 0},
    *[
        {"id": f"bP{i + 1}", "pieceType": "pawn", "color": "black", "col": i, "row": 1}
        for i in range(8)
    ],
    {"id": "wR1", "pieceType": "rook", "color": "white", "col": 0, "row": 7},
    {"id": "wN1", "pieceType": "knight", "color": "white", "col": 1, "row": 7},
    {"id": "wB1", "pieceType": "bishop", "color": "white", "col": 2, "row": 7},
    {"id": "wQ", "pieceType": "queen", "color": "white", "col": 3, "row": 7},
    {"id": "wK", "pieceType": "king", "color": "white", "col": 4, "row": 7},
    {"id": "wB2", "pieceType": "bishop", "color": "white", "col": 5, "row": 7},
    {"id": "wN2", "pieceType": "knight", "color": "white", "col": 6, "row": 7},
    {"id": "wR2", "pieceType": "rook", "color": "white", "col": 7, "row": 7},
    *[
        {"id": f"wP{i + 1}", "pieceType": "pawn", "color": "white", "col": i, "row": 6}
        for i in range(8)
    ],
]

GLYPHS = {
    "white": {
        "king": "♔",
        "queen": "♕",
        "rook": "♖",
        "bishop": "♗",
        "knight": "♘",
        "pawn": "♙",
    },
    "black": {
        "king": "♚",
        "queen": "♛",
        "rook": "♜",
        "bishop": "♝",
        "knight": "♞",
        "pawn": "♟",
    },
}


class Plugin:
    id = "chess"
    name = "Chess"
    version = "0.1.0"

    def __init__(self):
        self._handle = None
        self._token = None

    def on_load(self, handle):
        self._handle = handle

        handle.request_permission({"resource": "frame", "frameId": "chess.board", "ops": ["read", "write"]})
        handle.request_permission(
            {"resource": "object", "pattern": "chess.*", "ops": ["read", "write", "create", "destroy"]}
        )
        handle.request_permission(
            {"resource": "envvar", "pattern": "chess.*", "ops": ["read", "write", "register"]}
        )
        handle.request_permission({"resource": "event", "pattern": "chess.*", "ops": ["emit", "listen"]})
        handle.request_permission({"resource": "renderer", "ops": ["register", "update"]})

        handle.register_frame(
            {
                "id": "chess.board",
                "type": "grid",
                "meta": {"cols": 8, "rows": 8, "origin": "top-left"},
            }
        )

        for piece in INITIAL_PIECES:
            handle.create_object(
                {
                    "id": f"chess::piece::{piece['id']}",
                    "frameId": "chess.board",
                    "type": "chess.piece",
                    "position": [piece["col"], piece["row"]],
                    "state": {
                        "pieceType": piece["pieceType"],
                        "color": piece["color"],
                        "alive": True,
                        "hasMoved": False,
                    },
                    "tags": [piece["color"], piece["pieceType"]],
                }
            )

        handle.create_object(
            {
                "id": "chess::meta",
                "frameId": "__global__",
                "type": "chess.meta",
                "position": None,
                "state": {"status": "playing", "moveCount": 0},
                "tags": ["meta"],
            }
        )

        handle.register_envvar(
            {
                "key": "chess.is_white_phase",
                "defaultValue": "true",
                "owner": "chess",
                "readable": ["*"],
                "writable": ["chess"],
                "persist": False,
                "description": "Whether it is white's turn. true = white, false = black.",
            }
        )
        handle.register_envvar(
            {
                "key": "chess.move_count",
                "defaultValue": "0",
                "owner": "chess",
                "readable": ["*"],
                "writable": ["chess"],
                "persist": False,
                "description": "Total number of completed moves.",
            }
        )

        self._token = handle.register_renderer(
            {
                "viewportId": "chess.main",
                "minSize": {"w": 400, "h": 400},
                "aspectRatio": 1,
            }
        )
        self._render()

    def on_action(self, _handle, action):
        action_name = action.get("name")
        params = action.get("params", {})

        if action_name == "get_board":
            return self._get_board()
        if action_name == "move_piece":
            return self._move_piece(params)
        if action_name == "reset":
            return self._reset()
        return {"ok": False, "error": f"Unknown action: {action_name}"}

    def get_mcp_actions(self):
        return [
            {
                "name": "get_board",
                "description": "Return full board state, including alive pieces, turn information, and move count.",
                "input_schema": {},
                "example": {},
            },
            {
                "name": "move_piece",
                "description": (
                    "Move one piece from `from` to `to`. "
                    "Callers should check env var `chess.is_white_phase` before moving."
                ),
                "input_schema": {
                    "from": {
                        "type": "array",
                        "description": "Source square [col, row], both in range 0..7",
                        "required": True,
                    },
                    "to": {
                        "type": "array",
                        "description": "Target square [col, row], both in range 0..7",
                        "required": True,
                    },
                },
                "example": {"from": [4, 6], "to": [4, 4]},
            },
            {
                "name": "reset",
                "description": "Reset board, turn, move count, and all pieces to initial state.",
                "input_schema": {},
                "example": {},
            },
        ]

    def _get_board(self):
        pieces = self._handle.query_objects({"type": "chess.piece"})
        meta = self._handle.get_object("chess::meta")

        board = [[None for _ in range(8)] for _ in range(8)]
        for piece in pieces:
            if not piece.state.get("alive"):
                continue
            col, row = piece.position
            board[row][col] = {
                "id": piece.id,
                "pieceType": piece.state["pieceType"],
                "color": piece.state["color"],
            }

        is_white_phase = self._handle.get_envvar("chess.is_white_phase") == "true"
        move_count = int(self._handle.get_envvar("chess.move_count"))

        return {
            "ok": True,
            "board": board,
            "isWhitePhase": is_white_phase,
            "currentTurn": "white" if is_white_phase else "black",
            "moveCount": move_count,
            "status": meta.state.get("status", "playing"),
        }

    def _move_piece(self, params):
        from_pos = params.get("from")
        to_pos = params.get("to")

        if not isinstance(from_pos, list) or not isinstance(to_pos, list):
            return {"ok": False, "error": "from and to must be [col, row] arrays"}
        if len(from_pos) != 2 or len(to_pos) != 2:
            return {"ok": False, "error": "from and to must contain exactly two values"}

        fc, fr = from_pos
        tc, tr = to_pos
        if not all(isinstance(v, int) for v in [fc, fr, tc, tr]):
            return {"ok": False, "error": "coordinates must be integers"}
        if not all(0 <= v <= 7 for v in [fc, fr, tc, tr]):
            return {"ok": False, "error": "coordinates must be in range 0..7"}

        is_white_phase = self._handle.get_envvar("chess.is_white_phase") == "true"
        current_color = "white" if is_white_phase else "black"

        pieces = self._handle.query_objects({"type": "chess.piece"})
        piece = next(
            (
                p
                for p in pieces
                if p.state.get("alive") and p.position[0] == fc and p.position[1] == fr
            ),
            None,
        )
        if not piece:
            return {"ok": False, "error": f"no piece at [{fc}, {fr}]"}
        if piece.state["color"] != current_color:
            return {"ok": False, "error": f"it is {current_color}'s turn"}

        target = next(
            (
                p
                for p in pieces
                if p.state.get("alive") and p.position[0] == tc and p.position[1] == tr
            ),
            None,
        )
        if target and target.state["color"] == current_color:
            return {"ok": False, "error": "target square already has your own piece"}

        captured_id = None
        if target:
            self._handle.update_object(target.id, {"state": {**target.state, "alive": False}})
            captured_id = target.id
            self._handle.emit(
                "chess.piece_captured",
                {
                    "capturedId": target.id,
                    "byId": piece.id,
                },
            )

        self._handle.update_object(
            piece.id,
            {
                "position": [tc, tr],
                "state": {**piece.state, "hasMoved": True},
            },
        )

        move_count = int(self._handle.get_envvar("chess.move_count")) + 1
        self._handle.set_envvar("chess.is_white_phase", "false" if is_white_phase else "true")
        self._handle.set_envvar("chess.move_count", str(move_count))

        self._render()
        return {
            "ok": True,
            "movedId": piece.id,
            "from": from_pos,
            "to": to_pos,
            "capturedId": captured_id,
            "nextTurn": "black" if is_white_phase else "white",
            "moveCount": move_count,
        }

    def _reset(self):
        pieces = self._handle.query_objects({"type": "chess.piece"})
        for piece in pieces:
            self._handle.destroy_object(piece.id)

        for piece in INITIAL_PIECES:
            self._handle.create_object(
                {
                    "id": f"chess::piece::{piece['id']}",
                    "frameId": "chess.board",
                    "type": "chess.piece",
                    "position": [piece["col"], piece["row"]],
                    "state": {
                        "pieceType": piece["pieceType"],
                        "color": piece["color"],
                        "alive": True,
                        "hasMoved": False,
                    },
                    "tags": [piece["color"], piece["pieceType"]],
                }
            )

        self._handle.update_object("chess::meta", {"state": {"status": "playing", "moveCount": 0}})
        self._handle.set_envvar("chess.is_white_phase", "true")
        self._handle.set_envvar("chess.move_count", "0")
        self._render()
        return {"ok": True, "message": "board reset"}

    def _render(self):
        pieces = self._handle.query_objects({"type": "chess.piece"})
        is_white_phase = self._handle.get_envvar("chess.is_white_phase") == "true"
        move_count = self._handle.get_envvar("chess.move_count")

        cells = []
        for row in range(8):
            for col in range(8):
                bg = "#f0d9b5" if (row + col) % 2 == 0 else "#b58863"
                piece = next(
                    (
                        p
                        for p in pieces
                        if p.state.get("alive") and p.position[0] == col and p.position[1] == row
                    ),
                    None,
                )
                glyph = ""
                font_color = "#fff"
                if piece:
                    glyph = GLYPHS[piece.state["color"]][piece.state["pieceType"]]
                    font_color = "#fff" if piece.state["color"] == "white" else "#000"

                cells.append(
                    f"""
                    <div style="
                        width:50px;
                        height:50px;
                        background:{bg};
                        display:flex;
                        align-items:center;
                        justify-content:center;
                        font-size:32px;
                        color:{font_color};
                        text-shadow:0 1px 2px rgba(0,0,0,0.3);
                    ">{glyph}</div>
                    """
                )

        turn_text = "White to move" if is_white_phase else "Black to move"
        html = f"""
        <div style="font-family:sans-serif;padding:16px;background:#1a1a2e;border-radius:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div style="color:#94a3b8;font-size:14px;font-weight:500;">{turn_text}</div>
            <div style="color:#64748b;font-size:12px;">Moves: {move_count}</div>
          </div>
          <div style="
            display:grid;
            grid-template-columns:repeat(8, 50px);
            border:2px solid #334155;
            border-radius:4px;
            overflow:hidden;
          ">
            {''.join(cells)}
          </div>
          <div style="margin-top:12px;color:#475569;font-size:11px;text-align:center;">
            col: 0-7 left to right | row: 0-7 top to bottom
          </div>
        </div>
        """
        self._handle.update(self._token, html)


default = Plugin()
