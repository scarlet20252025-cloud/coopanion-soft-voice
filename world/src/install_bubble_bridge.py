"""Optional, reversible pet-page hooks for the standalone voice extension (official 0.1.4 / 0.2.0)."""
import argparse
import json
from pathlib import Path
import shutil

MARKER = 'SOFT_VOICE_BUBBLE_BRIDGE'
# Only these pet releases are verified for one of the hook sets below. A newer
# pet that already carries the hooks needs no patch at all, which is checked first.
VERIFIED_PATCH_VERSIONS = ('0.1.4', '0.2.0')
# Official pet 0.1.4 page.
HOOKS = [
    ("const host = window.petHost || null;", "const host = window.petHost || null;\n// SOFT_VOICE_BUBBLE_BRIDGE: all synchronization logic is in the extension client.\nlet voiceBubbleSync = null;\nvoid import('./soft-voice-bubble-sync.js').then(({ createVoiceBubbleSync }) => { voiceBubbleSync = createVoiceBubbleSync(); }).catch(() => {});"),
    ("case 'say': dropAsks();", "case 'say': voiceBubbleSync?.register(m.id, m.beats); dropAsks();"),
    ("function closeBubble() {", "function closeBubble() {\n  if (item?.kind === 'say') voiceBubbleSync?.closed(item.id);"),
    ("if (it.beatDone && T < it.holdUntil) return;", "if (it.beatDone) {\n        const synced = voiceBubbleSync?.hold(it.id, it.i === it.beats.length - 1);\n        if (synced === true || (synced !== false && T < it.holdUntil)) return;\n      }"),
    ("if (b.text) { openBubble('say', '<p class=\"b-text\"></p>'); sfx.pop(); }", "if (b.text) { openBubble('say', '<p class=\"b-text\"></p>'); if (it.i === 0) voiceBubbleSync?.shown(it.id); sfx.pop(); }"),
]
# Official pet 0.2.0 page as shipped with Coopanion 0.2.28. Coopanion 0.2.1 shipped
# 0.2.0 with the hooks already upstream (the marker check above skips patching);
# 0.2.28's rebuild of the same version has no hooks, and its stepDialog() moved
# the hold decision next to `cut` and draws the first beat through fitLine().
HOOKS_0_2_0 = [
    ("const host = window.petHost || null;", "const host = window.petHost || null;\n// SOFT_VOICE_BUBBLE_BRIDGE: all synchronization logic is in the extension client.\nlet voiceBubbleSync = null;\nvoid import('./soft-voice-bubble-sync.js').then(({ createVoiceBubbleSync }) => { voiceBubbleSync = createVoiceBubbleSync(); }).catch(() => {});"),
    ("case 'say': dropAsks();", "case 'say': voiceBubbleSync?.register(m.id, m.beats); dropAsks();"),
    ("function closeBubble() {", "function closeBubble() {\n  if (item?.kind === 'say') voiceBubbleSync?.closed(item.id);"),
    (
        "        const cut = !it.rush && queue.some((q) => q.kind === 'ask' || q.kind === 'dialog') ? it.extraHold : 0;\n        if (T < it.holdUntil - cut) return;",
        "        const cut = !it.rush && queue.some((q) => q.kind === 'ask' || q.kind === 'dialog') ? it.extraHold : 0;\n        const synced = voiceBubbleSync?.hold(it.id, it.i === it.beats.length - 1);\n        if (synced === true || (synced !== false && T < it.holdUntil - cut)) return;",
    ),
    (
        "      if (b.text) { openBubble('say', '<p class=\"b-text\"></p>'); fitLine(b.text); sfx.pop(); } else { bubble.hidden = true; }",
        "      if (b.text) { openBubble('say', '<p class=\"b-text\"></p>'); fitLine(b.text); if (it.i === 0) voiceBubbleSync?.shown(it.id); sfx.pop(); } else { bubble.hidden = true; }",
    ),
]
# Every validated page layout. A page is patched only when one whole set matches
# exactly once per anchor; otherwise the installer refuses and leaves it alone.
HOOK_SETS = (HOOKS, HOOKS_0_2_0)

def _apply(source, hooks):
    if MARKER in source:
        return source
    result = source
    for before, after in hooks:
        if result.count(before) != 1:
            raise ValueError('Pet page changed; cannot safely apply bubble hook: ' + before[:60])
        result = result.replace(before, after, 1)
    return result

def patched(source):
    """Apply the first hook set that matches this page; never guess."""
    if MARKER in source:
        return source
    errors = []
    for hooks in HOOK_SETS:
        try:
            return _apply(source, hooks)
        except ValueError as exc:
            errors.append(str(exc))
    raise ValueError(errors[0] if len(set(errors)) == 1 else '; '.join(errors))

def install_bridge(package, restore=False):
    package = Path(package).resolve()
    version = json.loads((package / 'package.json').read_text(encoding='utf-8-sig'))['version']
    page = package / 'web' / 'pet-app.js'
    backup = page.with_name('pet-app.js.soft-voice-original')
    current = page.read_text(encoding='utf-8')
    if restore:
        original = backup.read_text(encoding='utf-8')
        if current != patched(original):
            raise ValueError('Pet page has unrelated edits; restoration would overwrite them')
        page.write_text(original, encoding='utf-8')
    else:
        if MARKER in current:
            # An upstream pet release already carries the hooks; only keep the
            # browser client in step and report success.
            shutil.copy2(Path(__file__).with_name('bubble-client.js'), package / 'web' / 'soft-voice-bubble-sync.js')
            return page
        if version not in VERIFIED_PATCH_VERSIONS:
            raise ValueError('This bridge patches cortico-world-desktop-pet ' + ' / '.join(VERIFIED_PATCH_VERSIONS) +
                             ' only; ' + version + ' does not carry the hooks yet, so a new bridge is required')
        result = patched(current)
        if MARKER not in current and not backup.exists():
            shutil.copy2(page, backup)
        client = Path(__file__).with_name('bubble-client.js')
        shutil.copy2(client, package / 'web' / 'soft-voice-bubble-sync.js')
        page.write_text(result, encoding='utf-8')
    return page

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--desktop-pet', required=True)
    parser.add_argument('--restore', action='store_true')
    args = parser.parse_args()
    print('Bubble bridge ready:', install_bridge(args.desktop_pet, args.restore))
