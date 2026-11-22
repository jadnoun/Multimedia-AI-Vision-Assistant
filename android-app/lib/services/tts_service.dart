import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';

class TtsService {
  TtsService({FlutterTts? tts}) : _injectedTts = tts;

  final FlutterTts? _injectedTts;
  late final FlutterTts _tts = _injectedTts ?? FlutterTts();
  Future<void> _operations = Future<void>.value();
  int _generation = 0;
  bool _ready = false;
  bool _handlersInstalled = false;
  bool _timedOut = false;
  Completer<void>? _playback;
  bool _started = false;
  bool _nativeMaySpeak = false;

  // Serialize engine operations, but never put the playback wait in this queue:
  // Stop Session must be able to interrupt an utterance immediately.
  Future<void> _serialize(Future<void> Function() operation) {
    final next = _operations.then((_) => operation());
    _operations = next.then<void>((_) {}, onError: (Object e, StackTrace s) {});
    return next;
  }

  Future<T> _bounded<T>(Future<T> operation, String label) async {
    try {
      return await operation.timeout(const Duration(seconds: 10));
    } on TimeoutException {
      // A timed-out channel call cannot be withdrawn from the native plugin.
      // Do not rebind/replay over a call that might still execute later.
      _timedOut = true;
      throw StateError(
        'TTS $label timed out. Restart the app and check Android text-to-speech sample playback.',
      );
    }
  }

  void _installHandlers() {
    if (_handlersInstalled) return;
    _handlersInstalled = true;
    _tts.setStartHandler(() {
      _started = true;
      debugPrint('TTS playback started');
    });
    _tts.setCompletionHandler(() {
      debugPrint('TTS playback completed started=$_started');
      final playback = _playback;
      if (playback != null && !playback.isCompleted) {
        if (_started) {
          playback.complete();
        } else {
          playback.completeError(
            StateError('TTS completed without a playback start event.'),
          );
        }
      }
    });
    _tts.setCancelHandler(() {
      debugPrint('TTS native cancellation');
      _failPlayback(StateError('TTS playback was cancelled by Android.'));
    });
    _tts.setErrorHandler((message) {
      debugPrint('TTS engine error: $message');
      _ready = false;
      _failPlayback(StateError('TTS engine error: $message'));
    });
  }

  void _failPlayback(Object error) {
    final playback = _playback;
    if (playback != null && !playback.isCompleted) {
      playback.completeError(error);
    }
  }

  void _check(dynamic result, String operation) {
    debugPrint('TTS $operation result=$result');
    if (result != 1) {
      throw StateError(
        'TTS $operation failed (result=$result). Check Android TTS engine and voice data.',
      );
    }
  }

  Future<void> _ensureReady() async {
    if (_timedOut) {
      throw StateError('TTS has an unresolved native call. Restart the app.');
    }
    _installHandlers();
    if (_ready) return;
    final engines = await _bounded(_tts.getEngines, 'engine discovery');
    final engine = await _bounded(_tts.getDefaultEngine, 'default engine');
    debugPrint('TTS installed engines=$engines default=$engine');
    if (engine is! String ||
        engine.isEmpty ||
        engines is! List ||
        !engines.contains(engine)) {
      throw StateError(
        'No usable preferred Android TTS engine. Check Android text-to-speech settings.',
      );
    }
    // 4.2.5 setEngine awaits Android OnInit and throws on initialization failure.
    // Its Dart wrapper discards the native success value, so do not check for 1.
    await _bounded(_tts.setEngine(engine), 'engine initialization');
    _check(
      await _bounded(_tts.awaitSpeakCompletion(false), 'completion mode'),
      'completion mode',
    );
    _ready = true;
    debugPrint('TTS engine initialized: $engine');
  }

  Future<void> speak({required String text, required String language}) async {
    final generation = ++_generation;
    if (text.trim().isEmpty) return;
    if (language != 'en' && language != 'fr') {
      throw ArgumentError.value(language, 'language');
    }
    final locale = language == 'fr' ? 'fr-FR' : 'en-US';
    // Attach an error listener before native callbacks can arrive.
    final playback = Completer<void>();
    final completion = playback.future.then<Object?>(
      (_) => null,
      onError: (Object e) => e,
    );
    try {
      await _serialize(() async {
        if (generation != _generation) return;
        // Retire any older utterance before changing its configuration.
        if (_playback != null) await _stopNative();
        await _ensureReady();
        if (generation != _generation) return;
        final available = await _bounded(
          _tts.isLanguageAvailable(locale),
          'language availability',
        );
        debugPrint('TTS language=$locale available=$available');
        if (available != true) {
          throw StateError(
            'TTS voice $locale is unavailable. Check/install its voice data in Android text-to-speech settings.',
          );
        }
        _check(
          await _bounded(_tts.setLanguage(locale), 'language'),
          'language $locale',
        );
        _check(await _bounded(_tts.setSpeechRate(0.5), 'rate'), 'rate');
        _check(await _bounded(_tts.setVolume(1.0), 'volume'), 'volume');
        _check(await _bounded(_tts.setPitch(1.0), 'pitch'), 'pitch');
        if (generation != _generation) return;
        _started = false;
        _playback = playback;
        _nativeMaySpeak = true;
        debugPrint('TTS submitting language=$locale generation=$generation');
        _check(
          await _bounded(_tts.speak(text, focus: true), 'speak submission'),
          'speak submission',
        );
      });
      if (generation != _generation) return;
      final error = await completion.timeout(
        const Duration(seconds: 45),
        onTimeout: () => StateError(
          'TTS playback did not complete. Check Android sample playback and media volume.',
        ),
      );
      if (generation != _generation) return;
      if (error != null) throw error;
    } catch (error, stack) {
      debugPrint('TTS failure generation=$generation: $error\n$stack');
      if (generation != _generation) return;
      _ready = false;
      await _serialize(_stopNative);
      rethrow;
    } finally {
      if (identical(_playback, playback)) _playback = null;
    }
  }

  Future<void> _stopNative() async {
    final playback = _playback;
    _playback = null;
    if (playback != null && !playback.isCompleted) playback.complete();
    // No initialization/binding just to stop a service that has never spoken.
    if (!_nativeMaySpeak || _timedOut) return;
    try {
      _check(await _bounded(_tts.stop(), 'stop'), 'stop');
      _nativeMaySpeak = false;
    } catch (error) {
      _ready = false;
      debugPrint('TTS stop failed: $error');
      // Cancellation is best effort; the generation is already invalidated.
    }
  }

  Future<void> stop() {
    ++_generation;
    debugPrint('TTS stop requested generation=$_generation');
    final playback = _playback;
    _playback = null;
    if (playback != null && !playback.isCompleted) playback.complete();
    return _serialize(_stopNative);
  }
}
