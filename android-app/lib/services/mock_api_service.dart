
import '../models/session_model.dart';
import '../models/question_model.dart';
import 'api_service.dart';

class MockApiService implements ApiService {
  final Set<String> _sessions = {};
  int _sessionCounter = 0;

  @override
  Future<SessionModel> createSession(
    CreateSessionRequest request,
  ) async {
    if (!['en', 'fr', 'ar'].contains(request.language)) {
      throw ArgumentError('Unsupported session language');
    }

    final sessionId =
        'mock_session_${++_sessionCounter}';

    _sessions.add(sessionId);

    return SessionModel(
      sessionId: sessionId,
      language: request.language,
      createdAt: DateTime.now().toUtc(),
    );
  }

  @override
  Future<QuestionResponse> askQuestion(
    QuestionRequest request,
  ) async {
    if (!_sessions.contains(request.sessionId)) {
      throw StateError('Mock session not found');
    }

    final question = request.question.trim();

    if (question.isEmpty || question.length > 500) {
      throw ArgumentError(
        'Question must contain 1 to 500 characters',
      );
    }

    if (!['en', 'fr', 'ar'].contains(request.language)) {
      throw ArgumentError('Unsupported question language');
    }

    final answer = switch (request.language) {
      'fr' =>
        'J’ai entendu votre question. '
        'Les réponses de l’intelligence artificielle '
        'ne sont pas encore connectées.',
      'ar' =>
        'سمعت سؤالك. إجابات الذكاء الاصطناعي '
        'ليست متصلة بعد.',
      _ =>
        'I heard your question. '
        'AI answers are not connected yet.',
    };

    return QuestionResponse(
      answer: answer,
      language: request.language,
      uncertain: true,
      frameIds: const [],
      createdAt: DateTime.now().toUtc(),
    );
  }

  @override
  Future<void> deleteSession(String sessionId) async {
    if (!_sessions.remove(sessionId)) {
      throw StateError('Mock session not found');
    }
  }
}
