/**
 * Chess plugin implemented in JavaScript.
 */

const INITIAL_PIECES = [
  { id: 'bR1', pieceType: 'rook', color: 'black', col: 0, row: 0 },
  { id: 'bN1', pieceType: 'knight', color: 'black', col: 1, row: 0 },
  { id: 'bB1', pieceType: 'bishop', color: 'black', col: 2, row: 0 },
  { id: 'bQ', pieceType: 'queen', color: 'black', col: 3, row: 0 },
  { id: 'bK', pieceType: 'king', color: 'black', col: 4, row: 0 },
  { id: 'bB2', pieceType: 'bishop', color: 'black', col: 5, row: 0 },
  { id: 'bN2', pieceType: 'knight', color: 'black', col: 6, row: 0 },
  { id: 'bR2', pieceType: 'rook', color: 'black', col: 7, row: 0 },
  ...Array.from({ length: 8 }, (_, i) => ({
    id: `bP${i + 1}`,
    pieceType: 'pawn',
    color: 'black',
    col: i,
    row: 1,
  })),
  { id: 'wR1', pieceType: 'rook', color: 'white', col: 0, row: 7 },
  { id: 'wN1', pieceType: 'knight', color: 'white', col: 1, row: 7 },
  { id: 'wB1', pieceType: 'bishop', color: 'white', col: 2, row: 7 },
  { id: 'wQ', pieceType: 'queen', color: 'white', col: 3, row: 7 },
  { id: 'wK', pieceType: 'king', color: 'white', col: 4, row: 7 },
  { id: 'wB2', pieceType: 'bishop', color: 'white', col: 5, row: 7 },
  { id: 'wN2', pieceType: 'knight', color: 'white', col: 6, row: 7 },
  { id: 'wR2', pieceType: 'rook', color: 'white', col: 7, row: 7 },
  ...Array.from({ length: 8 }, (_, i) => ({
    id: `wP${i + 1}`,
    pieceType: 'pawn',
    color: 'white',
    col: i,
    row: 6,
  })),
]

const GLYPHS = {
  white: { king: '♔', queen: '♕', rook: '♖', bishop: '♗', knight: '♘', pawn: '♙' },
  black: { king: '♚', queen: '♛', rook: '♜', bishop: '♝', knight: '♞', pawn: '♟' },
}

export default {
  id: 'chess-js',
  name: 'Chess (JS)',
  version: '0.1.0',
  _handle: null,
  _token: null,

  onLoad(handle) {
    this._handle = handle

    handle.requestPermission({ resource: 'frame', frameId: 'chess-js.board', ops: ['read', 'write'] })
    handle.requestPermission({
      resource: 'object',
      pattern: 'chess-js.*',
      ops: ['read', 'write', 'create', 'destroy'],
    })
    handle.requestPermission({
      resource: 'envvar',
      pattern: 'chess-js.*',
      ops: ['read', 'write', 'register'],
    })
    handle.requestPermission({ resource: 'event', pattern: 'chess-js.*', ops: ['emit', 'listen'] })
    handle.requestPermission({ resource: 'renderer', ops: ['register', 'update'] })

    handle.registerFrame({
      id: 'chess-js.board',
      type: 'grid',
      meta: { cols: 8, rows: 8, origin: 'top-left' },
    })

    for (const piece of INITIAL_PIECES) {
      handle.createObject({
        id: `chess-js::piece::${piece.id}`,
        frameId: 'chess-js.board',
        type: 'chess-js.piece',
        position: [piece.col, piece.row],
        state: {
          pieceType: piece.pieceType,
          color: piece.color,
          alive: true,
          hasMoved: false,
        },
        tags: [piece.color, piece.pieceType],
      })
    }

    handle.registerEnvVar({
      key: 'chess-js.is_white_phase',
      defaultValue: 'true',
      owner: 'chess-js',
      readable: ['*'],
      writable: ['chess-js'],
      persist: false,
      description: "Whether it is white's turn. true = white, false = black.",
    })
    handle.registerEnvVar({
      key: 'chess-js.move_count',
      defaultValue: '0',
      owner: 'chess-js',
      readable: ['*'],
      writable: ['chess-js'],
      persist: false,
      description: 'Total number of completed moves.',
    })

    this._token = handle.registerRenderer({
      viewportId: 'chess-js.main',
      minSize: { w: 400, h: 400 },
      aspectRatio: 1,
    })
    this._render()
  },

  onAction(_handle, action) {
    switch (action.name) {
      case 'get_board':
        return this._getBoard()
      case 'move_piece':
        return this._movePiece(action.params || {})
      default:
        return { ok: false, error: `Unknown action: ${action.name}` }
    }
  },

  getMCPActions() {
    return [
      {
        name: 'get_board',
        description: 'Return full board state including alive pieces, turn and move count.',
        inputSchema: {},
        example: {},
      },
      {
        name: 'move_piece',
        description:
          'Move one piece from `from` to `to`. Callers should check env var `chess-js.is_white_phase` first.',
        inputSchema: {
          from: { type: 'array', description: 'Source square [col, row], both in range 0..7', required: true },
          to: { type: 'array', description: 'Target square [col, row], both in range 0..7', required: true },
        },
        example: { from: [4, 6], to: [4, 4] },
      },
    ]
  },

  _getBoard() {
    const pieces = this._handle.queryObjects({ type: 'chess-js.piece' })
    const board = Array.from({ length: 8 }, () => Array(8).fill(null))

    for (const piece of pieces) {
      if (!piece.state.alive) {
        continue
      }
      const [col, row] = piece.position
      board[row][col] = {
        id: piece.id,
        pieceType: piece.state.pieceType,
        color: piece.state.color,
      }
    }

    return {
      ok: true,
      board,
      isWhitePhase: this._handle.getEnvVar('chess-js.is_white_phase') === 'true',
      moveCount: parseInt(this._handle.getEnvVar('chess-js.move_count'), 10),
    }
  },

  _movePiece({ from, to }) {
    if (!Array.isArray(from) || !Array.isArray(to) || from.length !== 2 || to.length !== 2) {
      return { ok: false, error: 'from and to must be [col, row] arrays' }
    }

    const [fc, fr] = from
    const [tc, tr] = to
    if (![fc, fr, tc, tr].every((v) => Number.isInteger(v))) {
      return { ok: false, error: 'coordinates must be integers' }
    }
    if ([fc, fr, tc, tr].some((v) => v < 0 || v > 7)) {
      return { ok: false, error: 'coordinates must be in range 0..7' }
    }

    const isWhitePhase = this._handle.getEnvVar('chess-js.is_white_phase') === 'true'
    const currentColor = isWhitePhase ? 'white' : 'black'
    const pieces = this._handle.queryObjects({ type: 'chess-js.piece' })

    const piece = pieces.find((p) => p.state.alive && p.position[0] === fc && p.position[1] === fr)
    if (!piece) {
      return { ok: false, error: `no piece at [${fc}, ${fr}]` }
    }
    if (piece.state.color !== currentColor) {
      return { ok: false, error: `it is ${currentColor}'s turn` }
    }

    const target = pieces.find((p) => p.state.alive && p.position[0] === tc && p.position[1] === tr)
    if (target && target.state.color === currentColor) {
      return { ok: false, error: 'target square already has your own piece' }
    }

    if (target) {
      this._handle.updateObject(target.id, {
        state: { ...target.state, alive: false },
      })
    }

    this._handle.updateObject(piece.id, {
      position: [tc, tr],
      state: { ...piece.state, hasMoved: true },
    })

    const newCount = parseInt(this._handle.getEnvVar('chess-js.move_count'), 10) + 1
    this._handle.setEnvVar('chess-js.is_white_phase', isWhitePhase ? 'false' : 'true')
    this._handle.setEnvVar('chess-js.move_count', String(newCount))

    this._render()
    return {
      ok: true,
      movedId: piece.id,
      capturedId: target?.id ?? null,
      nextTurn: isWhitePhase ? 'black' : 'white',
      moveCount: newCount,
    }
  },

  _render() {
    const pieces = this._handle.queryObjects({ type: 'chess-js.piece' })
    const isWhitePhase = this._handle.getEnvVar('chess-js.is_white_phase') === 'true'
    const moveCount = this._handle.getEnvVar('chess-js.move_count')

    let cells = ''
    for (let row = 0; row < 8; row++) {
      for (let col = 0; col < 8; col++) {
        const bg = (row + col) % 2 === 0 ? '#e8d5b7' : '#a87d50'
        const piece = pieces.find((p) => p.state.alive && p.position[0] === col && p.position[1] === row)
        const glyph = piece ? GLYPHS[piece.state.color][piece.state.pieceType] : ''
        const fontColor = piece?.state.color === 'white' ? '#fff' : '#000'
        cells += `<div style="width:50px;height:50px;background:${bg};display:flex;align-items:center;justify-content:center;font-size:32px;color:${fontColor};">${glyph}</div>`
      }
    }

    const html = `
      <div style="font-family:sans-serif;padding:12px;background:#2d2d3a;border-radius:8px;">
        <div style="display:flex;justify-content:space-between;align-items:center;color:#94a3b8;font-size:14px;margin-bottom:8px;">
          <span>${isWhitePhase ? 'White to move' : 'Black to move'} (JS)</span>
          <span style="color:#64748b;font-size:12px;">Moves: ${moveCount}</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(8,50px);border:2px solid #444;">
          ${cells}
        </div>
      </div>
    `

    this._handle.update(this._token, html)
  },
}
