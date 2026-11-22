
class SessionModel {
  final String sessionId;
  final String language;
  final DateTime createdAt;

  const SessionModel({
    required this.sessionId,
    required this.language,
    required this.createdAt,
  });

  factory SessionModel.fromJson(Map<String, dynamic> json) {
    return SessionModel(
      sessionId: json['session_id'] as String,
      language: json['language'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }
}

class CreateSessionRequest {
  final String language;
  final String? deviceName;

  const CreateSessionRequest({
    required this.language,
    this.deviceName,
  });

  Map<String, dynamic> toJson() {
    return {
      'language': language,
      if (deviceName != null) 'device_name': deviceName,
    };
  }
}
