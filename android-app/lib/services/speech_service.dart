import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;

class SpeechService {
  final stt.SpeechToText _speech = stt.SpeechToText();
  Future<bool>? _initialization;
  List<stt.LocaleName> _locales = [];
  Completer<void>? _completion;
  Future<void>? _stopping;
  void Function(String)? _status;
  String? lastError;
  bool get isListening => _speech.isListening;

  Future<bool> initialize() => _initialization ??= _initialize();

  Future<bool> _initialize() async {
    final available = await _speech.initialize(
      onStatus: (status) {
        debugPrint('STT status=$status listening=$isListening');
        _status?.call(status);
        if (status == stt.SpeechToText.doneStatus) _complete();
      },
      onError: (error) {
        debugPrint('STT error=${error.errorMsg} permanent=${error.permanent}');
        lastError = error.errorMsg;
        _status?.call('error: ${error.errorMsg}');
        _complete();
      },
    );

    if (available) {
      _locales = await _speech.locales();
      debugPrint(
        'STT reported locales=${_locales.map((l) => l.localeId).join(', ')}',
      );
    }

    return available;
  }

  void _complete() {
    final completion = _completion;
    if (completion != null && !completion.isCompleted) completion.complete();
  }

  Future<void> startListening({
    required String language,
    required void Function(String words, bool isFinal) onResult,
    void Function(String status)? onStatus,
  }) async {
    if (!await initialize()) {
      throw StateError('Speech recognition is unavailable.');
    }
    final localeId = selectLocale(language, _locales);
    _completion = Completer<void>();
    _stopping = null;
    _status = onStatus;
    lastError = null;
    debugPrint('STT start locale=$localeId');
    await _speech.listen(
      onResult: (result) {
        debugPrint(
          'STT result final=${result.finalResult} chars=${result.recognizedWords.length}',
        );
        onResult(result.recognizedWords, result.finalResult);
        if (result.finalResult) _complete();
      },
      listenOptions: stt.SpeechListenOptions(
        localeId: localeId,
        partialResults: true,
        listenMode: stt.ListenMode.dictation,
        listenFor: const Duration(seconds: 60),
      ),
    );
  }

  @visibleForTesting
  static String selectLocale(String language, List<stt.LocaleName> locales) {
    if (language != 'en' && language != 'fr') {
      throw ArgumentError.value(language, 'language');
    }
    final matches = locales.where(
      (locale) =>
          locale.localeId.toLowerCase().split(RegExp('[-_]')).first == language,
    );
    if (matches.isEmpty) {
      // Android's locale list can omit languages supported by the online
      // recognizer. Absence is not proof of unavailability: request the exact
      // language and let the recognizer report an actual support/data error.
      final requested = language == 'fr' ? 'fr-FR' : 'en-US';
      debugPrint(
        'STT $requested not advertised; requesting explicitly (online recognition may need network).',
      );
      return requested;
    }
    final preferred = language == 'fr' ? 'fr-fr' : 'en-us';
    final locale = matches.firstWhere(
      (locale) =>
          locale.localeId.toLowerCase().replaceAll('_', '-') == preferred,
      orElse: () => matches.first,
    );
    return locale.localeId;
  }

  Future<void> stopListening() => _stopping ??= _finish();

  Future<void> _finish() async {
    final completion = _completion;
    if (completion == null) return;
    if (!completion.isCompleted) {
      await _speech.stop();
      // A watchdog for a recognizer that never sends a terminal callback.
      // Normal completion is driven by final result, done, or error.
      await completion.future.timeout(
        const Duration(seconds: 8),
        onTimeout: () {
          lastError = 'recognition_completion_timeout';
          _complete();
        },
      );
    }
  }

  Future<void> cancelListening() async {
    _status = null;
    _complete();
    await _speech.cancel();
  }
}
