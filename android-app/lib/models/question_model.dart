
class QuestionRequest {
  final String sessionId;
  final String question;
  final String language;

  const QuestionRequest({
    required this.sessionId,
    required this.question,
    required this.language,
  });

  Map<String, dynamic> toJson() {
    return {
      'session_id': sessionId,
      'question': question.trim(),
      'language': language,
    };
  }
}

class QuestionResponse {
  final String answer;
  final String language;
  final bool uncertain;
  final List<int> frameIds;
  final DateTime createdAt;

  const QuestionResponse({
    required this.answer,
    required this.language,
    required this.uncertain,
    required this.frameIds,
    required this.createdAt,
  });

  factory QuestionResponse.fromJson(Map<String, dynamic> json) {
    return QuestionResponse(
      answer: json['answer'] as String,
      language: json['language'] as String,
      uncertain: json['uncertain'] as bool,
      frameIds: (json['frame_ids'] as List)
          .map((id) => id as int)
          .toList(),
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }
}

