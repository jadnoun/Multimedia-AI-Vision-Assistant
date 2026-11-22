import 'package:flutter_test/flutter_test.dart';
import 'package:speech_to_text/speech_to_text.dart';
import 'package:ai_vision_assistant/services/speech_service.dart';

void main() {
  test('French absent from Android list is requested explicitly', () {
    expect(
      SpeechService.selectLocale('fr', [LocaleName('en_US', 'English')]),
      'fr-FR',
    );
  });
  test('empty Android list does not block English or French', () {
    expect(SpeechService.selectLocale('en', []), 'en-US');
    expect(SpeechService.selectLocale('fr', []), 'fr-FR');
  });
  test('preserves advertised English locale and prefers US when available', () {
    expect(
      SpeechService.selectLocale('en', [LocaleName('en_GB', 'English UK')]),
      'en_GB',
    );
    expect(
      SpeechService.selectLocale('en', [
        LocaleName('en_GB', 'UK'),
        LocaleName('en_US', 'US'),
      ]),
      'en_US',
    );
  });
  test('prefers advertised France locale and accepts other French regions', () {
    expect(
      SpeechService.selectLocale('fr', [
        LocaleName('fr_CA', 'Canada'),
        LocaleName('fr_FR', 'France'),
      ]),
      'fr_FR',
    );
    expect(
      SpeechService.selectLocale('fr', [LocaleName('fr-CA', 'Canada')]),
      'fr-CA',
    );
  });
  test('never silently substitutes English for unsupported app language', () {
    expect(() => SpeechService.selectLocale('de', []), throwsArgumentError);
  });
}
