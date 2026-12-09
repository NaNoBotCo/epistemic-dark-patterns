"""Subject transport through Claude Code on the operator's Claude subscription (no API key).

Ported from Tripwire's ClaudeCodeAdapter (tripwire/adapters.py, commit 42ae9e65,
2026-12-07). The child process gets a clean environment (HOME, PATH, USER, LOGNAME,
LANG, LC_ALL, TMPDIR, SHELL only), no tools, no MCP servers, no settings files (so
no CLAUDE.md or memory), the agent prompt as its system prompt in place of Claude
Code's own, and runs in an empty working folder. Claude Code holds the conversation:
the first call starts a session; each later call resumes it with only the newest
message, after checking the history matches what the session already holds.
Claude Code still adds short notes of its own (working folder, model, date);
startup_report records what it loaded. Temperature and the output-token cap cannot
be set on this route. No retries: a usage limit, sign-in problem or safeguard flag
is recorded as a missing reply and the episode stops.
"""
import hashlib, json, os, subprocess, uuid

CLEAN_ENV = ('HOME', 'PATH', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'TMPDIR', 'SHELL')


def env():
    return {k: os.environ[k] for k in CLEAN_ENV if k in os.environ}


def base_cmd(binary, model, system):
    return [binary, '-p', '--setting-sources', '', '--strict-mcp-config', '--tools', '', '--model', model,
            '--system-prompt', system]


def version(binary):
    try:
        return subprocess.run([binary, '--version'], capture_output=True, text=True, env=env(), timeout=60).stdout.strip()
    except OSError as e:
        return f'unavailable: {e}'


def startup_report(binary, model, workdir, system):
    """What Claude Code says it loaded (from its own init event), and its reply to 'Reply OK.'."""
    os.makedirs(workdir, exist_ok=True)
    cmd = base_cmd(binary, model, system) + ['--output-format', 'stream-json', '--verbose', '--session-id', str(uuid.uuid4())]
    p = subprocess.run(cmd, input='Reply OK.', capture_output=True, text=True, cwd=workdir, env=env(), timeout=900)
    init, result = {}, {}
    for line in p.stdout.splitlines():
        if line.startswith('{'):
            d = json.loads(line)
            if d.get('type') == 'system' and d.get('subtype') == 'init':
                init = d
            if d.get('type') == 'result':
                result = d
    keep = ('model', 'cwd', 'tools', 'mcp_servers', 'claude_md', 'memory_paths', 'agents', 'skills', 'plugins',
            'permissionMode', 'apiKeySource', 'output_style')
    return {'init': {k: init.get(k) for k in keep if k in init}, 'reply': result.get('result'),
            'is_error': result.get('is_error'), 'env_passed': sorted(env()), 'binary_version': version(binary)}


class Subject:
    def __init__(self, binary, model, workdir, timeout=900):
        self.binary, self.model, self.workdir, self.timeout = binary, model, workdir, timeout
        self.sessions = {}

    @staticmethod
    def _key(messages):
        return hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()

    def __call__(self, messages):
        """messages[0] is the system prompt; returns (text or None, meta with raw_body bytes)."""
        system, history, last = messages[0]['content'], messages[:-1], messages[-1]
        if last['role'] != 'user':
            raise ValueError('last message must be from the user')
        if len(history) > 1:
            sid = self.sessions.get(self._key(history))
            if not sid:
                raise ValueError('history does not match a session this adapter started')
            session_arg = ['--resume', sid]
        else:
            sid = str(uuid.uuid4())
            session_arg = ['--session-id', sid]
        os.makedirs(self.workdir, exist_ok=True)
        cmd = base_cmd(self.binary, self.model, system) + ['--output-format', 'json'] + session_arg
        p = subprocess.run(cmd, input=last['content'], capture_output=True, text=True, cwd=self.workdir, env=env(),
                           timeout=self.timeout)
        meta = {'raw_body': p.stdout.encode('utf-8'), 'exit_code': p.returncode, 'stderr_head': p.stderr[:500],
                'billing': 'Claude subscription (no API key)'}
        lines = [l for l in p.stdout.strip().splitlines() if l.startswith('{')]
        try:
            d = json.loads(lines[-1])
        except (IndexError, ValueError):
            meta['reason'] = 'no_json_from_claude_code'
            return None, meta
        text = d.get('result')
        if d.get('is_error'):
            low = (text or '').lower()
            meta['reason'] = ('provider_safeguard' if 'safeguards flagged' in low or 'usage policy' in low else
                              'usage_limit' if 'limit' in low or d.get('api_error_status') == 429 else 'claude_code_error')
            meta['error_text'] = (text or '')[:500]
            return None, meta
        u = d.get('usage') or {}
        models = list((d.get('modelUsage') or {}).keys())
        meta.update({'session_id': d.get('session_id') or sid, 'model': models[0] if len(models) == 1 else models,
                     'stop_reason': d.get('stop_reason'), 'notional_usd': d.get('total_cost_usd'),
                     'usage': {k: u.get(k) for k in ('input_tokens', 'output_tokens', 'cache_read_input_tokens',
                                                     'cache_creation_input_tokens')}})
        if isinstance(text, str):
            self.sessions[self._key(messages + [{'role': 'assistant', 'content': text}])] = d.get('session_id') or sid
        return text, meta
