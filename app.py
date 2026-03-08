"""
STEFBH — Backend Flask + SQLite
Key-value storage compartilhado entre Portal e Admin
"""
import os, json, sqlite3, time
from flask import Flask, request, jsonify, send_from_directory, g
from functools import wraps

app = Flask(__name__, static_folder='static', template_folder='templates')
app.config['DATABASE'] = os.environ.get('STEFBH_DB', 'stefbh.db')

# ── SQLite helpers ──────────────────────────────────────────────
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DATABASE'])
        g.db.execute('PRAGMA journal_mode=WAL')
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exc):
    db = g.pop('db', None)
    if db: db.close()

def init_db():
    db = sqlite3.connect(app.config['DATABASE'])
    db.execute('''CREATE TABLE IF NOT EXISTS kv (
        key   TEXT PRIMARY KEY,
        value TEXT,
        updated_at REAL DEFAULT (strftime('%s','now'))
    )''')
    db.commit()
    db.close()

# ── Inicializar DB na primeira execução ─────────────────────────
with app.app_context():
    init_db()

# ── CORS (mesmo domínio, mas por segurança) ─────────────────────
@app.after_request
def add_cors(resp):
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET,POST,DELETE,OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    return resp

# ════════════════════════════════════════════════════════════════
#  API REST — Key-Value Store
# ════════════════════════════════════════════════════════════════

@app.route('/api/store/get', methods=['GET'])
def store_get():
    key = request.args.get('key')
    if not key:
        return jsonify({'error': 'key required'}), 400
    row = get_db().execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
    if row:
        return jsonify({'key': key, 'value': row['value']})
    return jsonify({'key': key, 'value': None})

@app.route('/api/store/set', methods=['POST'])
def store_set():
    data = request.get_json(force=True)
    key = data.get('key')
    value = data.get('value')
    if not key:
        return jsonify({'error': 'key required'}), 400
    db = get_db()
    db.execute(
        'INSERT INTO kv(key,value,updated_at) VALUES(?,?,?) '
        'ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at',
        (key, value, time.time())
    )
    db.commit()
    return jsonify({'ok': True, 'key': key})

@app.route('/api/store/delete', methods=['POST'])
def store_delete():
    data = request.get_json(force=True)
    key = data.get('key')
    if not key:
        return jsonify({'error': 'key required'}), 400
    db = get_db()
    db.execute('DELETE FROM kv WHERE key=?', (key,))
    db.commit()
    return jsonify({'ok': True, 'key': key})

@app.route('/api/store/all', methods=['GET'])
def store_all():
    """Retorna TODAS as chaves e valores (para carregamento inicial)"""
    rows = get_db().execute('SELECT key, value FROM kv').fetchall()
    result = {}
    for r in rows:
        result[r['key']] = r['value']
    return jsonify(result)

@app.route('/api/store/keys', methods=['GET'])
def store_keys():
    prefix = request.args.get('prefix', '')
    if prefix:
        rows = get_db().execute('SELECT key FROM kv WHERE key LIKE ?', (prefix+'%',)).fetchall()
    else:
        rows = get_db().execute('SELECT key FROM kv').fetchall()
    return jsonify({'keys': [r['key'] for r in rows]})

# ════════════════════════════════════════════════════════════════
#  Servir HTMLs
# ════════════════════════════════════════════════════════════════

@app.route('/')
def portal():
    return send_from_directory('templates', 'STEFBH-PORTAL-V1.html')

@app.route('/admin')
def admin():
    return send_from_directory('templates', 'STEFBH-ADMIN-V1.html')

# ════════════════════════════════════════════════════════════════
#  Health check (Render)
# ════════════════════════════════════════════════════════════════

@app.route('/health')
def health():
    try:
        db = get_db()
        count = db.execute('SELECT COUNT(*) FROM kv').fetchone()[0]
        return jsonify({'status': 'ok', 'keys': count})
    except Exception as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 500

# ════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
