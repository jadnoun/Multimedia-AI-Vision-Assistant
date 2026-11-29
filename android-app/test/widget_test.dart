import 'package:material_ui/material_ui.dart';

import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ai_vision_assistant/main.dart';
import 'package:ai_vision_assistant/services/speech_service.dart';
import 'package:ai_vision_assistant/services/tts_service.dart';

class FakeSpeech extends SpeechService {
  void Function(String, bool)? result;
  Completer<void> finished = Completer<void>();
  Completer<void>? starting;
  int starts = 0;
  int stops = 0;
  @override
  Future<bool> initialize() async => true;
  @override
  bool get isListening => true;
  @override
  Future<void> startListening({
    required String language,
    required void Function(String, bool) onResult,
    void Function(String)? onStatus,
  }) async {
    starts++;
    result = onResult;
    onStatus?.call('listening');
    await starting?.future;
  }

  @override
  Future<void> stopListening() async {
    stops++;
    await finished.future;
  }

  @override
  Future<void> cancelListening() async {
    if (!finished.isCompleted) finished.complete();
  }
}

class FakeTts extends TtsService {
  final replies = <String>[];
  bool failPlayback = false;
  @override
  Future<void> stop() async {}
  @override
  Future<void> speak({required String text, required String language}) async {
    if (failPlayback) throw StateError('TTS engine unavailable');
    replies.add(text);
  }
}

void main() {
  Future<void> open(WidgetTester tester, FakeSpeech speech, FakeTts tts) async {
    tester.view.physicalSize = const Size(1080, 1920);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(AIVisionAppForTest(speech: speech, tts: tts));
    await tester.tap(find.text('START LIVE\nSTREAMING'));
    await tester.pumpAndSettle();
  }

  testWidgets('release waits for late result and speaks exactly once', (
    tester,
  ) async {
    final speech = FakeSpeech();
    final tts = FakeTts();
    await open(tester, speech, tts);
    final hold = await tester.startGesture(
      tester.getCenter(find.text('HOLD TO TALK\nRELEASE TO FINISH')),
    );
    await tester.pump();
    speech.result!('What is in front of me?', false);
    await tester.pump();
    await hold.up();
    await tester.pump();
    expect(tts.replies, isEmpty);
    speech.result!('', true);
    speech.finished.complete();
    await tester.pumpAndSettle();
    expect(speech.starts, 1);
    expect(speech.stops, 1);
    expect(tts.replies, [
      'I heard your question. AI answers are not connected yet.',
    ]);
  });
  testWidgets('release during startup sends only one stop', (tester) async {
    final speech = FakeSpeech()..starting = Completer<void>();
    final tts = FakeTts();
    await open(tester, speech, tts);
    final hold = await tester.startGesture(
      tester.getCenter(find.text('HOLD TO TALK\nRELEASE TO FINISH')),
    );
    await tester.pump();
    await hold.up();
    await tester.pump();
    speech.starting!.complete();
    await tester.pump();
    speech.finished.complete();
    await tester.pumpAndSettle();
    expect(speech.stops, 1);
    expect(tts.replies, isEmpty);
  });
  testWidgets('Stop Session discards late callbacks', (tester) async {
    final speech = FakeSpeech();
    final tts = FakeTts();
    await open(tester, speech, tts);
    final hold = await tester.startGesture(
      tester.getCenter(find.text('HOLD TO TALK\nRELEASE TO FINISH')),
    );
    await tester.pump();
    await tester.tap(find.text('Stop Session'));
    await tester.pump();
    speech.result!('stale question', true);
    await hold.up();
    await tester.pumpAndSettle();
    expect(tts.replies, isEmpty);
    expect(find.text('START LIVE\nSTREAMING'), findsOneWidget);
  });
  testWidgets('French reply waits for release after early final', (
    tester,
  ) async {
    final speech = FakeSpeech();
    final tts = FakeTts();
    await open(tester, speech, tts);
    await tester.tap(find.text('Français'));
    await tester.pump();
    final hold = await tester.startGesture(
      tester.getCenter(find.text('MAINTENEZ POUR PARLER\nRELÂCHEZ POUR FINIR')),
    );
    await tester.pump();
    speech.result!('Que voyez-vous ?', true);
    speech.finished.complete();
    await tester.pump();
    expect(tts.replies, isEmpty);
    await hold.up();
    await tester.pumpAndSettle();
    expect(tts.replies, [
      "J’ai entendu votre question. Les réponses de l’intelligence artificielle ne sont pas encore connectées.",
    ]);
  });
  testWidgets('pointer cancellation discards question', (tester) async {
    final speech = FakeSpeech();
    final tts = FakeTts();
    await open(tester, speech, tts);
    final hold = await tester.startGesture(
      tester.getCenter(find.text('HOLD TO TALK\nRELEASE TO FINISH')),
    );
    await tester.pump();
    speech.result!('discard this', false);
    await hold.cancel();
    await tester.pumpAndSettle();
    speech.result!('late final', true);
    await tester.pump();
    expect(tts.replies, isEmpty);
    expect(speech.stops, 0);
  });
  testWidgets('playback failure is visible instead of a playing message', (
    tester,
  ) async {
    final speech = FakeSpeech();
    final tts = FakeTts()..failPlayback = true;
    await open(tester, speech, tts);
    final hold = await tester.startGesture(
      tester.getCenter(find.text('HOLD TO TALK\nRELEASE TO FINISH')),
    );
    await tester.pump();
    speech.result!('question', true);
    speech.finished.complete();
    await hold.up();
    await tester.pumpAndSettle();
    expect(find.textContaining('Voice error:'), findsOneWidget);
    expect(find.textContaining('Preparing demo reply...'), findsNothing);
  });
}

class AIVisionAppForTest extends StatelessWidget {
  const AIVisionAppForTest({
    super.key,
    required this.speech,
    required this.tts,
  });
  final SpeechService speech;
  final TtsService tts;
  @override
  Widget build(BuildContext context) => MaterialApp(
    home: HomeScreen(speechService: speech, ttsService: tts),
  );
}
