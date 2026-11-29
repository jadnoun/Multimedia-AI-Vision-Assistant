import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ai_vision_assistant/services/tts_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('flutter_tts');
  final calls = <MethodCall>[];
  var languageAvailable = true;
  var failInit = false;
  Completer<void>? initialization;
  Future<void> event(String method, [dynamic argument = true]) async {
    await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage(
          'flutter_tts',
          const StandardMethodCodec().encodeMethodCall(
            MethodCall(method, argument),
          ),
          (_) {},
        );
  }

  setUp(() {
    calls.clear();
    languageAvailable = true;
    failInit = false;
    initialization = null;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          calls.add(call);
          switch (call.method) {
            case 'getEngines':
              return ['com.google.android.tts'];
            case 'getDefaultEngine':
              return 'com.google.android.tts';
            case 'setEngine':
              await initialization?.future;
              if (failInit) {
                throw PlatformException(
                  code: 'TtsError',
                  message: 'Failed to initialize',
                );
              }
              return 1;
            case 'isLanguageAvailable':
              return languageAvailable;
            default:
              return 1;
          }
        });
  });
  tearDown(
    () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null),
  );
  Future<void> untilSpeak() async {
    for (var i = 0; i < 100 && !calls.any((c) => c.method == 'speak'); i++) {
      await Future<void>.delayed(Duration.zero);
    }
    expect(calls.any((c) => c.method == 'speak'), isTrue);
  }

  test('initializes preferred engine once and selects exact English/French locales', () async {
    final service = TtsService();
    await service.stop();
    expect(calls, isEmpty);
    for (final language in ['en', 'fr']) {
      calls.removeWhere((c) => c.method == 'speak');
      final playback = service.speak(text: 'test', language: language);
      await untilSpeak();
      var completed = false;
      unawaited(playback.then((_) => completed = true));
      await event('speak.onStart');
      expect(completed, isFalse);
      await event('speak.onComplete');
      await playback;
    }
    expect(calls.where((c) => c.method == 'setEngine').length, 1);
    expect(
      calls.where((c) => c.method == 'setLanguage').map((c) => c.arguments),
      ['en-US', 'fr-FR'],
    );
  });
  test(
    'initialization failure surfaces and a later request can recover',
    () async {
      final service = TtsService();
      failInit = true;
      await expectLater(
        service.speak(text: 'test', language: 'en'),
        throwsA(isA<PlatformException>()),
      );
      expect(calls.where((c) => c.method == 'speak'), isEmpty);
      failInit = false;
      final playback = service.speak(text: 'test', language: 'en');
      await untilSpeak();
      await event('speak.onStart');
      await event('speak.onComplete');
      await playback;
      expect(calls.where((c) => c.method == 'setEngine').length, 2);
    },
  );
  test(
    'unavailable French fails without English fallback or playback',
    () async {
      languageAvailable = false;
      await expectLater(
        TtsService().speak(text: 'bonjour', language: 'fr'),
        throwsA(isA<StateError>()),
      );
      expect(
        calls.where((c) => c.method == 'isLanguageAvailable').single.arguments,
        'fr-FR',
      );
      expect(calls.where((c) => c.method == 'speak'), isEmpty);
    },
  );
  test('Stop Session during binding prevents stale submission', () async {
    initialization = Completer<void>();
    final service = TtsService();
    final playback = service.speak(text: 'stale', language: 'en');
    while (!calls.any((c) => c.method == 'setEngine')) {
      await Future<void>.delayed(Duration.zero);
    }
    final stopped = service.stop();
    initialization!.complete();
    await stopped;
    await playback;
    expect(calls.where((c) => c.method == 'speak'), isEmpty);
  });
  test(
    'stop interrupts playback wait without waiting for completion',
    () async {
      final service = TtsService();
      final playback = service.speak(text: 'test', language: 'en');
      await untilSpeak();
      await event('speak.onStart');
      await service.stop();
      await playback;
      expect(calls.where((c) => c.method == 'speak').length, 1);
      expect(calls.last.method, 'stop');
    },
  );
  test('engine playback errors surface rather than hanging', () async {
    final service = TtsService();
    final playback = service.speak(text: 'test', language: 'en');
    final assertion = expectLater(playback, throwsA(isA<StateError>()));
    await untilSpeak();
    await event('speak.onError', 'not bound');
    await assertion;
  });
  test('a newer reply replaces a request waiting for initialization', () async {
    initialization = Completer<void>();
    final service = TtsService();
    final old = service.speak(text: 'old', language: 'en');
    while (!calls.any((c) => c.method == 'setEngine')) {
      await Future<void>.delayed(Duration.zero);
    }
    final current = service.speak(text: 'new', language: 'fr');
    initialization!.complete();
    await untilSpeak();
    await event('speak.onStart');
    await event('speak.onComplete');
    await old;
    await current;
    final submitted = calls.where((c) => c.method == 'speak').toList();
    expect(submitted.length, 1);
    // flutter_tts uses a plain string on the Windows test host; Android uses
    // a map containing text and audio-focus preference.
    final arguments = submitted.single.arguments;
    expect(arguments is Map ? arguments['text'] : arguments, 'new');
    expect(
      calls.where((c) => c.method == 'setLanguage').single.arguments,
      'fr-FR',
    );
  });
}
