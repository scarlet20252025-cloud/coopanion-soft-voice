"""Full-ICL Q8 Vulkan engine: automatic iGPU selection, explicit discrete GPU opt-in."""
import ctypes as C
import hashlib
import json
import os
import time
from pathlib import Path
from .native_abi import Init, Params, Voice, Audio, Chunk, Cancel, F32
from .config import reference, REFERENCE_TEXT
from .languages import normalize_language

MODEL_HASHES = {
    'model': 'd54dbaf10591421fa764ed630d764efa717ae40cd959bd48c66d4eb1af226426',
    'codec': '1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94',
}


class GenerationLimitError(RuntimeError):
    """Only this request failed; the synchronous native context is reusable."""


def vulkan_devices():
    """Enumerate hardware GPUs without loading a model or silently selecting one."""
    class Create(C.Structure):
        _fields_ = [('sType', C.c_uint32), ('next', C.c_void_p), ('flags', C.c_uint32),
                    ('app', C.c_void_p), ('nl', C.c_uint32), ('layers', C.c_void_p),
                    ('ne', C.c_uint32), ('extensions', C.c_void_p)]
    v = C.WinDLL('vulkan-1.dll')
    v.vkCreateInstance.argtypes = [C.POINTER(Create), C.c_void_p, C.POINTER(C.c_void_p)]
    v.vkCreateInstance.restype = C.c_int
    v.vkEnumeratePhysicalDevices.argtypes = [C.c_void_p, C.POINTER(C.c_uint32), C.c_void_p]
    v.vkGetPhysicalDeviceProperties.argtypes = [C.c_void_p, C.c_void_p]
    v.vkDestroyInstance.argtypes = [C.c_void_p, C.c_void_p]
    instance = C.c_void_p(); create = Create(); create.sType = 1
    if v.vkCreateInstance(C.byref(create), None, C.byref(instance)):
        raise RuntimeError('Vulkan instance unavailable')
    try:
        count = C.c_uint32()
        if v.vkEnumeratePhysicalDevices(instance, C.byref(count), None):
            raise RuntimeError('Cannot enumerate Vulkan devices')
        devices = (C.c_void_p * count.value)()
        if v.vkEnumeratePhysicalDevices(instance, C.byref(count), devices):
            raise RuntimeError('Vulkan device list changed; retry')
        matches = []
        for i, device in enumerate(devices):
            buf = C.create_string_buffer(4096)
            v.vkGetPhysicalDeviceProperties(device, buf)
            kind = int.from_bytes(buf.raw[16:20], 'little')
            actual = buf.raw[20:276].split(b'\0')[0].decode('utf-8')
            if kind in (1,2):
                matches.append({'index':i,'name':actual,'kind':'integrated' if kind==1 else 'discrete',
                                'vendorId':int.from_bytes(buf.raw[8:12],'little')})
        return matches
    finally:
        v.vkDestroyInstance(instance, None)

def integrated_devices():
    return [{'index':d['index'],'name':d['name']} for d in vulkan_devices() if d['kind']=='integrated']

def explicit_device(name):
    matches=[d for d in vulkan_devices() if d['name']==name]
    if len(matches)!=1:raise RuntimeError('Selected Vulkan GPU is missing or ambiguous; no automatic fallback')
    return matches[0]


def integrated_device(name):
    matches=[d['index'] for d in integrated_devices() if d['name']==name]
    if len(matches)!=1:
        raise RuntimeError('Expected exactly one matching integrated GPU; no discrete GPU fallback')
    return matches[0]


def select_integrated_name(name=None):
    """Bind the default integrated GPU for a portable bundle.

    A discrete GPU is never selected implicitly: it shares VRAM with games and
    the user must name it. Machines without any integrated GPU therefore get an
    actionable error instead of a silent choice, and the message lists every
    detected GPU so an empty integrated list is not read as "no GPU found".
    """
    devices=integrated_devices()
    if name:
        if len([d for d in devices if d['name']==name])==1:return name
    elif len(devices)==1:return devices[0]['name']
    detected=vulkan_devices()
    if not detected:
        raise RuntimeError('没有检测到可用的 Vulkan 显卡。请先安装显卡驱动，再重新运行安装器。')
    names='、'.join(d['name'] for d in detected)
    if not devices:
        raise RuntimeError('本机没有核显，无法自动选择设备。独显必须由用户显式指定，例如：-DeviceName "'+
                           detected[0]['name']+'"。已检测到：'+names)
    raise RuntimeError('检测到多个核显，请用 -DeviceName 指定其中一个；独显必须显式指定。已检测到：'+names)


def settings(runtime, *, cached_verification=False, device_name=None):
    config = json.loads((Path(runtime)/'native-runtime.json').read_text(encoding='utf-8'))
    speech_only = config.get('speechOnly')
    if speech_only and (speech_only.get('format') != 1 or speech_only.get('sourceHashes') != MODEL_HASHES):
        raise ValueError('Unsupported speech-only model provenance')
    for key in ('dll', 'model', 'codec'):
        path = Path(config[key]).resolve()
        if not path.is_file():
            raise ValueError('Missing native runtime file: ' + key)
        expected = (speech_only['hashes'][key] if speech_only else MODEL_HASHES[key]) if key != 'dll' else config['dllSha256']
        from .integrity_cache import verify
        verify(path, expected, Path(runtime)/'integrity-cache' if cached_verification and key != 'dll' else None)
        config[key] = str(path)
    context = config.get('kvContext', 4096)
    if type(context) is not int or context < 1024 or context > 4096 or context % 256:
        raise ValueError('kvContext must be a multiple of 256 between 1024 and 4096')
    config['kvContext'] = context
    if type(config.get('compactGraphs', False)) is not bool:
        raise ValueError('compactGraphs must be boolean')
    if type(config.get('streamTextEmbedding', False)) is not bool:
        raise ValueError('streamTextEmbedding must be boolean')
    if type(config.get('adaptiveKv', False)) is not bool:
        raise ValueError('adaptiveKv must be boolean')
    reference()
    explicit=device_name or (config['deviceName'] if config.get('deviceSelectedExplicitly') is True else None)
    if explicit:
        device=explicit_device(explicit)
        config.update(deviceIndex=device['index'],deviceName=device['name'],deviceType=device['kind'],vendorId=device.get('vendorId'))
    else:
        config['deviceIndex'] = integrated_device(config['deviceName'])
        config['deviceType']='integrated'
    return config

def configure_vulkan(config):
    """Keep UMA zero-copy; avoid the measured slow mapped-VRAM path on NVIDIA Windows."""
    nvidia=config.get('deviceType')=='discrete' and config.get('vendorId')==0x10de
    if nvidia:
        os.environ['GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM']='1'
        os.environ.pop('GGML_VK_PREFER_HOST_MEMORY',None)
        os.environ.pop('GGML_VK_ALLOW_SYSMEM_FALLBACK',None)
    if config.get('adaptiveKv', False): os.environ['QWEN_TTS_ADAPTIVE_KV']='1'
    else: os.environ.pop('QWEN_TTS_ADAPTIVE_KV',None)
    return {'memoryPolicy':'device-local' if nvidia else 'backend-default',
            'disableHostVisibleVram':os.environ.get('GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM')=='1',
            'cpuThreads':4,'kvContext':config['kvContext'],
            'compactGraphs':config.get('compactGraphs',False),'streamTextEmbedding':config.get('streamTextEmbedding',False),
            'adaptiveKv':config.get('adaptiveKv',False),'kvPrecision':'FP32'}


class NativeEngine:
    sample_rate = 24000
    # Target speech language (native ABI name, see languages.py). The reference
    # voice stays the fixed approved one; only what it speaks changes.
    language = 'Chinese'
    # Re-anchor longer replies at natural clause boundaries. Short utterances
    # retain their approved seed, sampling and waveform unchanged.
    speech_piece_limit = 32
    speech_piece_target = 24

    def __init__(self, runtime, voice_pack=None, *, use_reference_cache=True, buffer_mode='adaptive', on_stage=None, device_name=None):
        started = time.perf_counter()
        self.startup_timings = {}
        self.ctx = None; self.voice = Voice(); self.dirs = []
        self.cached_arrays = None
        from .pcm_cache import PCMCache
        self.pcm_cache = PCMCache()
        self.cache_repeated = True
        if buffer_mode not in ('fixed', 'adaptive'): raise ValueError('Unknown startup buffer mode')
        self.buffer_mode = buffer_mode
        self.reference_path = reference()
        self.reference_text = REFERENCE_TEXT
        if voice_pack:
            from .voice_pack import load
            self.reference_path, pack = load(voice_pack)
            self.reference_text = pack['referenceText']
        report = on_stage or (lambda name, detail: None)
        report('validate_model','正在校验模型文件并检查所选 GPU')
        config = settings(runtime, cached_verification=True,device_name=device_name)
        self.startup_timings['validationMs'] = round((time.perf_counter()-started)*1000)
        class MemoryStatus(C.Structure):
            _fields_ = [('length', C.c_uint32), ('load', C.c_uint32)] + [
                (n, C.c_uint64) for n in ('total', 'available', 'pageTotal', 'pageAvailable',
                                         'virtualTotal', 'virtualAvailable', 'extended')]
        memory = MemoryStatus(); memory.length = C.sizeof(memory)
        from .memory_policy import loading_requirement
        minimum = loading_requirement(config)
        report('check_memory','正在检查加载所需的系统内存')
        measured = C.windll.kernel32.GlobalMemoryStatusEx(C.byref(memory))
        self.startup_timings['availableBeforeLoadGiB'] = round(memory.available/1024**3, 4) if measured else None
        if not measured or memory.available < minimum*1024**3:
            raise RuntimeError(f'Native voice needs at least {minimum:g} GiB free RAM before loading; keeping text only')
        os.environ['GGML_BACKEND'] = 'Vulkan0'
        os.environ['GGML_VK_VISIBLE_DEVICES'] = str(config['deviceIndex'])
        os.environ['QWEN_CPU_THREADS'] = '4'
        self.runtime_parameters=configure_vulkan(config)
        os.environ['QWEN_TTS_KV_CONTEXT'] = str(config['kvContext'])
        if config.get('compactGraphs', False): os.environ['QWEN_TTS_COMPACT_GRAPHS'] = '1'
        else: os.environ.pop('QWEN_TTS_COMPACT_GRAPHS', None)
        if config.get('streamTextEmbedding', False): os.environ['QWEN_TTS_STREAM_TEXT_EMBEDDING'] = '1'
        else: os.environ.pop('QWEN_TTS_STREAM_TEXT_EMBEDDING', None)
        kernel = C.windll.kernel32
        kernel.GetCurrentProcess.restype = C.c_void_p
        kernel.SetPriorityClass.argtypes = [C.c_void_p, C.c_ulong]
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
            raise RuntimeError('Cannot lower worker priority')
        try:
            for folder in [str(Path(config['dll']).parent)] + config['dllDirectories']:
                self.dirs.append(os.add_dll_directory(folder))
            self.dll = C.CDLL(config['dll'])
            self.adaptive_kv = config.get('adaptiveKv', False)
            if self.adaptive_kv:
                from .native_capabilities import require_adaptive_kv
                require_adaptive_kv(self.dll)
            if config.get('streamTextEmbedding', False):
                from .native_capabilities import require_text_stream
                require_text_stream(self.dll)
            signatures = {
                'qt_version': ([], C.c_char_p), 'qt_last_error': ([], C.c_char_p),
                'qt_init_default_params': ([C.POINTER(Init)], None),
                'qt_init': ([C.POINTER(Init)], C.c_void_p), 'qt_free': ([C.c_void_p], None),
                'qt_tts_default_params': ([C.POINTER(Params)], None),
                'qt_extract_voice_ref': ([C.c_void_p, F32, C.c_int, C.POINTER(Voice)], C.c_int),
                'qt_voice_ref_free': ([C.POINTER(Voice)], None),
                'qt_synthesize': ([C.c_void_p, C.POINTER(Params), C.POINTER(Audio)], C.c_int),
                'qt_audio_free': ([C.POINTER(Audio)], None),
            }
            for name, (args, result) in signatures.items():
                fn = getattr(self.dll, name); fn.argtypes = args; fn.restype = result
            if not self.dll.qt_version().decode().startswith('51512f1 '):
                raise RuntimeError('Unverified native engine revision')
            init = Init(); self.dll.qt_init_default_params(C.byref(init))
            if init.abi_version != 5:
                raise RuntimeError('Unsupported native ABI')
            init.talker_path = config['model'].encode(); init.codec_path = config['codec'].encode()
            init.max_batch = 1; init.use_fa = False
            loading = time.perf_counter()
            report('load_model','正在加载模型权重与推理缓存')
            self.ctx = self.dll.qt_init(C.byref(init))
            self.startup_timings['modelInitMs'] = round((time.perf_counter()-loading)*1000)
            if not self.ctx:
                raise RuntimeError(self.dll.qt_last_error().decode())
            report('prepare_voice','正在准备已确认的音色特征')
            from . import reference_cache
            cache = reference_cache.cache_path(runtime, config, self.reference_path)
            fixed = config.get('speechOnly')
            if fixed:
                if not use_reference_cache:
                    raise ValueError('Speech-only runtime requires pre-extracted reference features')
                if hashlib.sha256(self.reference_path.read_bytes()).hexdigest() != fixed['referenceSha256']:
                    raise ValueError('Speech-only runtime is bound to its reference voice; build a new profile for this voice or restore the full runtime')
                feature_path = Path(runtime) / 'voice-features.json'
                if hashlib.sha256(feature_path.read_bytes()).hexdigest() != fixed['featuresSha256']:
                    raise ValueError('Speech-only reference features checksum mismatch; rebuild this profile')
                features = reference_cache.read(feature_path)
                if features is None:
                    raise ValueError('Speech-only reference features invalid; rebuild this profile')
            else:
                features = reference_cache.read(cache) if use_reference_cache else None
            self.reference_cache_hit = features is not None
            if features is not None:
                emb, codes, frames = features
                # Python owns these arrays. Never pass them to the C malloc/free API.
                self.cached_arrays = ((C.c_float * len(emb))(*emb), (C.c_int32 * len(codes))(*codes))
                self.voice = Voice(self.cached_arrays[0], len(emb), self.cached_arrays[1], frames, 16)
            else:
                import soundfile as sf
                ref, rate = sf.read(self.reference_path, dtype='float32')
                if rate != 24000 or ref.ndim != 1:
                    raise ValueError('Invalid reference format')
                if self.dll.qt_extract_voice_ref(self.ctx, ref.ctypes.data_as(F32), len(ref), C.byref(self.voice)):
                    raise RuntimeError(self.dll.qt_last_error().decode())
                if use_reference_cache:
                    try:
                        reference_cache.write(cache, list(self.voice.ref_spk_emb[:self.voice.ref_spk_dim]),
                                              list(self.voice.ref_codes[:16*self.voice.ref_T]), self.voice.ref_T)
                    except (OSError, ValueError):
                        pass  # Read-only cache must not break speech.
                    # Extraction-only encoder weights and scratch allocations are lazy in upstream.
                    # Recreate the context once to release them; the malloc-owned reference survives.
                    self.dll.qt_free(self.ctx); self.ctx = None
                    self.ctx = self.dll.qt_init(C.byref(init))
                    if not self.ctx:
                        raise RuntimeError(self.dll.qt_last_error().decode())
            self.device_name = config['deviceName']
            self.device_type = config['deviceType']
            self.vendor_id = config.get('vendorId')
            self.runtime_parameters['minimumFreeGiB'] = minimum
            self._conditioning_signature = self.conditioning_signature()
            self.voice_conditioning = {'referenceSha256':hashlib.sha256(self.reference_path.read_bytes()).hexdigest(),
                                       'conditioningSha256':self._conditioning_signature,
                                       'mode':'full-icl', 'pieceLimit':self.speech_piece_limit}
            self.update_pcm_cache_state()
            self.update_cache_state()
            self.startup_timings['totalMs'] = round((time.perf_counter()-started)*1000)
        except BaseException:
            self.close(); raise

    def update_cache_state(self):
        # Called only after initialization / completed synchronous synthesis.
        # Never query mutable native state while a request is in flight.
        if getattr(self, 'adaptive_kv', False) and self.ctx:
            capacity, limit, size = C.c_int(), C.c_int(), C.c_uint64()
            if not self.dll.qt_adaptive_kv_state(self.ctx, C.byref(capacity), C.byref(limit), C.byref(size)):
                raise RuntimeError('Native progressive KV state unavailable')
            self.runtime_parameters.update(kvCapacity=capacity.value, kvContext=limit.value,
                                           kvAllocatedMiB=round(size.value/1024**2, 3))

    def update_pcm_cache_state(self):
        state = self.pcm_cache.status()
        self.runtime_parameters.update(pcmCache=state, pcmCacheBytes=state['bytes'],
                                       pcmCacheMaximumBytes=state['maximumBytes'],
                                       pcmCacheHits=state['hits'], pcmCacheMisses=state['misses'],
                                       pcmCacheEntries=state['entries'])

    def conditioning_signature(self):
        voice = self.voice
        if (not voice.ref_spk_emb or voice.ref_spk_dim != 1024 or not voice.ref_codes
                or not 1 <= voice.ref_T <= 1024 or voice.num_codebooks != 16 or not self.reference_text.strip()):
            raise RuntimeError('Missing full reference conditioning; default voice fallback is disabled')
        h = hashlib.sha256(self.reference_text.encode('utf-8'))
        h.update(C.string_at(voice.ref_spk_emb, voice.ref_spk_dim*C.sizeof(C.c_float)))
        h.update(C.string_at(voice.ref_codes, voice.ref_T*16*C.sizeof(C.c_int32)))
        return h.hexdigest()

    def synthesize_stream(self, text, key, receive, on_complete=None):
        import numpy as np
        if not self.ctx:
            raise RuntimeError('Native engine closed')
        if not text.strip() or len(text) > 60:
            raise ValueError('Native synthesis requires 1-60 characters per piece')
        if self.conditioning_signature() != self._conditioning_signature:
            raise RuntimeError('Reference conditioning changed; refusing to switch voice mid-utterance')
        language = normalize_language(getattr(self, 'language', 'Chinese'))
        # The same words in another language are different audio: the cache key
        # must carry the language or an English line could replay Chinese PCM.
        cache_key = (self._conditioning_signature, language, text)
        cached = self.pcm_cache.get(cache_key) if self.cache_repeated else None
        self.last_cache_hit = cached is not None
        if cached is not None:
            self.last_start_buffer = {'productionRtf': 0, 'chunks': len(cached), 'bufferSeconds': sum(len(b) for b in cached)/24000}
            for block in cached:
                receive(block, 24000)
            self.update_pcm_cache_state()
            if on_complete: on_complete()
            return
        p = Params(); self.dll.qt_tts_default_params(C.byref(p))
        from .speech_text import complete_native_piece
        p.text = complete_native_piece(text, language).encode(); p.lang = language.encode(); p.ref_text = self.reference_text.encode()
        p.speaker = None  # Always use the full reference, never a native preset.
        p.ref_spk_emb = self.voice.ref_spk_emb; p.ref_spk_dim = self.voice.ref_spk_dim
        p.ref_codes = self.voice.ref_codes; p.ref_T = self.voice.ref_T
        p.seed = 44; p.max_new_tokens = 360
        p.temperature = .9; p.top_k = 50; p.top_p = 1; p.repetition_penalty = 1.05
        p.subtalker_temperature = .9; p.subtalker_top_k = 50; p.subtalker_top_p = 1
        pending = []; capture = []; capture_bytes = 0; count = 0; total_samples = 0; opened = False; errors = []; started = time.perf_counter()
        self.last_start_buffer = None
        from .start_buffer import StartBuffer
        gate = StartBuffer(fixed=getattr(self, 'buffer_mode', 'adaptive') == 'fixed')
        @Cancel
        def cancel(user): return time.perf_counter()-started > 60
        @Chunk
        def chunk(samples, n, user):
            nonlocal count, total_samples, opened, capture_bytes
            try:
                data = np.ctypeslib.as_array(samples, shape=(n,)).copy()
                if not np.isfinite(data).all(): raise ValueError('Nonfinite audio')
                if self.cache_repeated and capture_bytes <= self.pcm_cache.maximum:
                    capture_bytes += data.nbytes
                    if capture_bytes <= self.pcm_cache.maximum: capture.append(data)
                    else: capture.clear()
                total_samples += n
                if opened:
                    receive(data, 24000)
                else:
                    pending.append(data); count += n
                    if gate.feed(n, time.perf_counter()):
                        self.last_start_buffer = {'chunks':gate.chunks,'bufferSeconds':count/24000,
                                                  'targetSeconds':gate.target_seconds,'maxGap':gate.max_gap,
                                                  'productionRtf':gate.production_rtf}
                        receive(np.concatenate(pending), 24000); pending.clear(); opened = True
                return True
            except Exception as exc:
                errors.append(exc); return False
        p.cancel = cancel; p.on_chunk = chunk; out = Audio()
        try:
            status = self.dll.qt_synthesize(self.ctx, C.byref(p), C.byref(out))
        finally:
            self.dll.qt_audio_free(C.byref(out))
        if status or errors:
            raise RuntimeError(str(errors[0]) if errors else self.dll.qt_last_error().decode())
        # The native API reports success even when generation hits its frame cap.
        # Do not label a potentially truncated utterance as complete.
        if total_samples >= p.max_new_tokens * 1920:
            self.update_cache_state()
            raise GenerationLimitError('Speech reached the generation limit; output may be incomplete')
        if not total_samples:
            raise RuntimeError('Native engine returned no audio')
        self.update_cache_state()
        if pending: receive(np.concatenate(pending), 24000)
        # Only fully successful, untruncated PCM can become reusable. No presets
        # or approximate text matching; a fresh model/voice starts with no cache.
        if self.cache_repeated and capture and capture_bytes <= self.pcm_cache.maximum:
            self.pcm_cache.put(cache_key, capture)
        self.update_pcm_cache_state()
        # Queue the final (possibly shorter than the start buffer) chunk before
        # telling the audio thread it can stop. Otherwise a drained previous
        # piece could end playback between completion and this final enqueue.
        if on_complete: on_complete()

    def close(self):
        if getattr(self, 'pcm_cache', None):
            self.pcm_cache.clear()
            if hasattr(self, 'runtime_parameters'): self.update_pcm_cache_state()
        if getattr(self, 'dll', None) and not self.cached_arrays:
            self.dll.qt_voice_ref_free(C.byref(self.voice))
        if self.ctx:
            self.dll.qt_free(self.ctx); self.ctx = None
        self.voice = Voice(); self.cached_arrays = None
        for folder in self.dirs: folder.close()
        self.dirs.clear()
