
import 'package:flutter/foundation.dart';
import 'package:google_mlkit_language_id/google_mlkit_language_id.dart';

enum LanguageValidationResult {
  accepted,
  wrongLanguage,
  undetermined,
}

class LanguageValidationService {
  final LanguageIdentifier _identifier =
      LanguageIdentifier(confidenceThreshold: 0.5);

  Future<LanguageValidationResult> validate({
    required String text,
    required String selectedLanguage,
  }) async {
    if (selectedLanguage != 'en' &&
        selectedLanguage != 'fr') {
      throw ArgumentError(
        'Unsupported language: $selectedLanguage',
      );
    }

    final sentence = text.trim();

    if (sentence.isEmpty) {
      return LanguageValidationResult.undetermined;
    }

    final detectedLanguage =
        await _identifier.identifyLanguage(sentence);

    debugPrint(
      'LANGUAGE CHECK: selected=$selectedLanguage '
      'detected=$detectedLanguage',
    );

    if (detectedLanguage == 'und') {
      return LanguageValidationResult.undetermined;
    }

    final languageCode =
        detectedLanguage.toLowerCase().split('-').first;

    if (languageCode == selectedLanguage) {
      return LanguageValidationResult.accepted;
    }

    return LanguageValidationResult.wrongLanguage;
  }

  Future<void> dispose() async {
    await _identifier.close();
  }
}
