
import '../models/session_model.dart';
import '../models/question_model.dart';

abstract class ApiService {
  // POST /api/v1/sessions
  Future<SessionModel> createSession(
    CreateSessionRequest request,
  );

  // POST /api/v1/questions
  Future<QuestionResponse> askQuestion(
    QuestionRequest request,
  );

  // DELETE /api/v1/sessions/{session_id}
  Future<void> deleteSession(String sessionId);
}
