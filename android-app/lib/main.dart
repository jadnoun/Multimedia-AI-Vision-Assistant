import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'models/question_model.dart';
import 'models/session_model.dart';
import 'services/api_service.dart';
import 'services/http_api_service.dart';
import 'services/camera_streaming_service.dart';
import 'services/language_validation_service.dart';
import 'services/mock_api_service.dart';
import 'services/session_bridge_service.dart';
import 'services/speech_service.dart';
import 'services/tts_service.dart';
import 'services/whip_publisher_service.dart';
import 'widgets/camera_preview_panel.dart';

// Default stays mock to preserve the independently tested app.
// Real integration build example:
// flutter run --dart-define=USE_REAL_API=true \
//   --dart-define=BACKEND_URL=http://192.168.1.9:8000 \
//   --dart-define=WHIP_URL=http://192.168.1.9:8889/camera/whip
const bool useRealApi = bool.fromEnvironment('USE_REAL_API', defaultValue: false);
const String backendUrl = String.fromEnvironment('BACKEND_URL');
const String whipUrl = String.fromEnvironment(
  'WHIP_URL',
  defaultValue: 'http://192.168.1.9:8889/camera/whip',
);

void main() {
  runApp(const AIVisionApp());
}

class AIVisionApp extends StatelessWidget {
  const AIVisionApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AI Vision Assistant',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(useMaterial3: true),
      home: const HomeScreen(
        enableCamera: true,
        enableLanguageValidation: true,
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({
    super.key,
    this.speechService,
    this.ttsService,
    this.apiService,
    this.enableCamera = false,
    this.enableLanguageValidation = false,
  });

  final SpeechService? speechService;
  final TtsService? ttsService;
  final ApiService? apiService;
  final bool enableCamera;
  final bool enableLanguageValidation;
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  static const Color navy = Color(0xFF091B3A);
  static const Color green = Color(0xFF007C56);
  static const Color blue = Color(0xFF075BDD);
  late final SpeechService _speechService =
      widget.speechService ?? SpeechService();
  late final TtsService _ttsService = widget.ttsService ?? TtsService();
  final CameraStreamingService _cameraService = CameraStreamingService();
  final WhipPublisherService _whipPublisher = WhipPublisherService(
    whipUrl: whipUrl,
  );
  Future<void>? _publishingStart;
  Future<void>? _mediaCleanup;
  bool _startingSession = false;
  late final LanguageValidationService _languageValidator =
      LanguageValidationService();
  late final ApiService _apiService = widget.apiService ??
      (useRealApi ? HttpApiService(baseUrl: backendUrl) : MockApiService());
  bool get _usingRealApi => widget.apiService == null && useRealApi;
  String? _sessionId;
  int _sessionEpoch = 0;

  String language = 'en';
  bool showingVoiceScreen = false;
  int notice = 0;

  String _voiceMessage = '';
  String _recognizedWords = '';
  bool _holdingToTalk = false;
  bool _finishingQuestion = false;
  Future<void>? _startingSpeech;
  int? _touchPointer;
  int _generation = 0;
  bool _allowPreviewTap = true;
  Future<void>? _cancelling;

  String t(String english, String french) =>
      language == 'en' ? english : french;

  String get status {
    if (_voiceMessage.isNotEmpty) return _voiceMessage;
    if (notice == 1) {
      return t(
        _usingRealApi
            ? 'Voice ready. Hold the blue area to talk, then release.'
            : 'Voice demo ready. Hold the blue area to talk, then release.',
        _usingRealApi
            ? 'Voix prête. Maintenez la zone bleue pour parler, puis relâchez.'
            : 'Démo vocale prête. Maintenez la zone bleue pour parler, puis relâchez.',
      );
    }
    return t(
      'Ready. Choose your language, then start the session.',
      'Prêt. Choisissez votre langue, puis démarrez la session.',
    );
  }

  // Start one shared camera capture, create a session, then publish via WHIP.
  Future<void> startPreview() async {
    if (!_allowPreviewTap || showingVoiceScreen || _startingSession) return;
    _startingSession = true;
    final epoch = ++_sessionEpoch;
    if (_usingRealApi && backendUrl.isEmpty) {
      _startingSession = false;
      setState(() {
        _voiceMessage = t(
          'Backend URL is missing. Rebuild with --dart-define=BACKEND_URL=http://YOUR-LAPTOP-IP:8000',
          'Adresse du serveur manquante. Configurez BACKEND_URL lors du lancement.',
        );
      });
      return;
    }

    try {
      // Allow a previous Stop Session to finish releasing its camera.
      final cleanup = _mediaCleanup;
      if (cleanup != null) await cleanup;
      if (!mounted || epoch != _sessionEpoch) return;

      // Start capture BEFORE displaying CameraPreviewPanel so the panel
      // cannot simultaneously open a second camera stream.
      if (widget.enableCamera) {
        await _cameraService.startCamera();
        if (!mounted || epoch != _sessionEpoch) {
          await _cameraService.stopCamera();
          return;
        }
      }

      setState(() {
        showingVoiceScreen = true;
        notice = 1;
        _voiceMessage = t(
          _usingRealApi
              ? 'Preparing session and speech recognition...'
              : 'Preparing mock session and speech recognition...',
          _usingRealApi
              ? 'Préparation de la session et de la reconnaissance vocale...'
              : 'Préparation de la session simulée et de la reconnaissance vocale...',
        );
      });

      final available = await _speechService.initialize();
      if (!mounted || !showingVoiceScreen || epoch != _sessionEpoch) return;
      if (!available) {
        setState(() {
          _voiceMessage = t(
            'Speech recognition is unavailable.',
            'La reconnaissance vocale est indisponible.',
          );
        });
        return;
      }

      final session = await _apiService.createSession(
        CreateSessionRequest(
          deviceName: 'Motorola Moto G 5G',
          language: language,
        ),
      );
      if (!mounted || !showingVoiceScreen || epoch != _sessionEpoch) {
        await _deleteSessionSafely(session.sessionId);
        return;
      }

      _sessionId = session.sessionId;
      debugPrint('API session created: ${session.sessionId}');

      if (_usingRealApi) {
        debugPrint('RTSP WORKER SESSION ID: ${session.sessionId}');

        // Notify the dashboard without interrupting the camera session.
        unawaited(
          SessionBridgeService()
              .announceSession(session.sessionId)
              .catchError((Object error) {
                debugPrint('Dashboard session notification failed: $error');
              }),
        );
      }

      setState(() {
        _voiceMessage = t(
          _usingRealApi
              ? 'Session ready. Connecting live camera...'
              : 'Mock session ready. Connecting camera to MediaMTX...',
          _usingRealApi
              ? 'Session prête. Connexion de la caméra...'
              : 'Session simulée prête. Connexion de la caméra à MediaMTX...',
        );
      });

      if (widget.enableCamera) {
        final cameraStream = _cameraService.localStream;
        if (cameraStream == null) {
          throw StateError('Camera stream is missing');
        }
        _publishingStart = _whipPublisher.start(cameraStream);
        try {
          await _publishingStart;
          if (!mounted || !showingVoiceScreen || epoch != _sessionEpoch) {
            return;
          }
          setState(() {
            _voiceMessage = t(
              'WHIP negotiation completed. Check MediaMTX for live video. Hold to talk.',
              'Négociation WHIP terminée. Vérifiez la vidéo dans MediaMTX. Maintenez pour parler.',
            );
          });
        } catch (error) {
          debugPrint('WHIP publish failed: $error');
          if (!mounted || !showingVoiceScreen || epoch != _sessionEpoch) {
            return;
          }
          setState(() {
            _voiceMessage = t(
              'Camera preview works, but video publishing failed: $error',
              'La caméra fonctionne, mais la diffusion a échoué : $error',
            );
          });
        }
      } else {
        setState(() {
          _voiceMessage = t(
            _usingRealApi
                ? 'Session ready. Hold the blue area to speak.'
                : 'Mock session ready. Hold the blue area to speak.',
            _usingRealApi
                ? 'Session prête. Maintenez la zone bleue pour parler.'
                : 'Session simulée prête. Maintenez la zone bleue pour parler.',
          );
        });
      }
    } catch (error) {
      if (!mounted || epoch != _sessionEpoch || !showingVoiceScreen) {
        // Camera start can fail before the voice screen is shown.
        if (mounted && epoch == _sessionEpoch) {
          setState(() {
            _voiceMessage = 'Camera startup error: $error';
          });
        }
        return;
      }
      setState(() {
        _voiceMessage =
            '${t('Session error:', 'Erreur de session :')} $error';
      });
    } finally {
      _startingSession = false;
    }
  }

  Future<void> _stopMedia() async {
    // Wait for an in-flight WHIP POST before deleting the WHIP session.
    final starting = _publishingStart;
    if (starting != null) {
      try {
        await starting;
      } catch (_) {
        // Failed publication is already reported to the screen.
      }
    }
    _publishingStart = null;
    try {
      await _whipPublisher.stop();
    } catch (error) {
      debugPrint('WHIP cleanup error: $error');
    }
    try {
      await _cameraService.stopCamera();
    } catch (error) {
      debugPrint('Camera cleanup error: $error');
    }
  }


  Future<void> _deleteSessionSafely(String sessionId) async {
    try {
      await _apiService.deleteSession(sessionId);
      debugPrint('API session deleted: $sessionId');
    } catch (error) {
      debugPrint('API session deletion failed: $error');
    } finally {
      if (_usingRealApi) {
        try {
          await SessionBridgeService().clearSession(sessionId);
          debugPrint('Dashboard session cleared: $sessionId');
        } catch (error) {
          debugPrint('Dashboard session clear failed: $error');
        }
      }
    }
  }


  // Start listening as soon as the finger touches the large blue area.
  void _beginHold() {
    if (!showingVoiceScreen ||
        _sessionId == null ||
        _holdingToTalk ||
        _finishingQuestion) {
      return;
    }

    _holdingToTalk = true;
    _recognizedWords = '';
    setState(() {
      _voiceMessage = t(
        'Preparing microphone... Keep holding and speak.',
        'Préparation du microphone... Maintenez appuyé et parlez.',
      );
    });
    _startingSpeech = _startRecognition(++_generation);
  }

  Future<void> _startRecognition(int generation) async {
    await _cancelling;
    try {
      // Stop previous spoken answers before listening.
      await _ttsService.stop();

      if (!mounted ||
          generation != _generation ||
          !_holdingToTalk ||
          !showingVoiceScreen) {
        return;
      }

      // Clear the previous question.
      _recognizedWords = '';

      await _speechService.startListening(
        language: language,
        onStatus: (status) {
          if (!mounted ||
              generation != _generation ||
              !showingVoiceScreen ||
              !_holdingToTalk) {
            return;
          }
          setState(() {
            _voiceMessage = status == 'listening'
                ? t('Listening... Keep holding.', 'Écoute... Maintenez appuyé.')
                : status.startsWith('error:')
                ? '${t('Microphone error:', 'Erreur microphone :')} $status'
                : t(
                    'Recognition ended. Release to finish; hold again for another question.',
                    'Reconnaissance terminée. Relâchez pour finir ; maintenez à nouveau pour une autre question.',
                  );
          });
        },
        onResult: (words, isFinal) {
          debugPrint('MIC CALLBACK: chars=${words.length}, isFinal=$isFinal');

          if (!mounted || generation != _generation || !showingVoiceScreen) {
            return;
          }

          // Save recognized words, including partial results.
          if (words.trim().isNotEmpty) {
            _recognizedWords = words.trim();
          }

          if (_holdingToTalk) {
            setState(() {
              _voiceMessage = isFinal
                  ? t(
                      'Recognition ended. Release to hear the reply.',
                      'Reconnaissance terminée. Relâchez pour entendre la réponse.',
                    )
                  : _recognizedWords.isEmpty
                  ? t(
                      'Listening... Keep holding.',
                      'Écoute... Maintenez appuyé.',
                    )
                  : '${t('Listening:', 'Écoute :')} $_recognizedWords';
            });
          }
        },
      );

      debugPrint('MIC STARTED: isListening=${_speechService.isListening}');
    } catch (error) {
      debugPrint('MIC ERROR: $error');

      if (!mounted || generation != _generation) return;

      setState(() {
        _voiceMessage =
            '${t('Microphone error:', 'Erreur microphone :')} $error';
      });
    }
  }

  // Releasing the finger finishes this question and speaks a DEMO response.
  Future<void> _endHold() async {
    if (!_holdingToTalk || _finishingQuestion) return;
    _holdingToTalk = false;
    final generation = _generation;
    _finishingQuestion = true;

    setState(() {
      _voiceMessage = t(
        'Finishing speech recognition...',
        'Finalisation de la reconnaissance vocale...',
      );
    });

    try {
      // Handles releasing before Android has finished starting recognition.
      await _startingSpeech;
      if (!mounted || generation != _generation || !showingVoiceScreen) return;

      await _speechService.stopListening();

      if (!mounted || generation != _generation || !showingVoiceScreen) return;

      final question = _recognizedWords.trim();
      if (question.isEmpty) {
        setState(() {
          _voiceMessage = t(
            'No words recognized. Hold the blue area and try again. ${_speechService.lastError ?? ''}',
            'Aucun mot reconnu. Maintenez la zone bleue et réessayez.',
          );
        });
        return;
      }

      // Check the recognized text before calling the selected API.
      // This is an optional feature so pre-existing HomeScreen widget tests
      // can continue using their injected speech and TTS fakes.
      if (widget.enableLanguageValidation) {
        // Very short phrases such as "hello" or "oui" are too ambiguous
        // for reliable text-based language identification.
        final words = question.split(RegExp(r'\s+'));
        if (words.length >= 3 && question.length >= 15) {
          setState(() {
            _voiceMessage = t(
              'Checking the spoken language...',
              'Vérification de la langue parlée...',
            );
          });
          final validation = await _languageValidator.validate(
            text: question,
            selectedLanguage: language,
          );
          if (!mounted || generation != _generation || !showingVoiceScreen) {
            return;
          }
          if (validation == LanguageValidationResult.wrongLanguage) {
            setState(() {
              _voiceMessage = t(
                'Please speak in English. Hold to try again.',
                'Veuillez parler en français. Maintenez pour réessayer.',
              );
            });
            return;
          }
          if (validation == LanguageValidationResult.undetermined) {
            setState(() {
              _voiceMessage = t(
                'Language could not be identified. Please repeat a longer sentence in English.',
                'Langue non identifiée. Répétez une phrase plus longue en français.',
              );
            });
            return;
          }
        }
      }

      setState(() {
        _voiceMessage =
            '${t('You said:', 'Vous avez dit :')} $question\n'
            '${_usingRealApi ? t('Processing question...', 'Traitement de la question...') : t('Preparing demo reply...', 'Préparation de la réponse de démonstration...')}';
      });

      // Use the API interface; mock is the default unless enabled at build time.
      final sessionId = _sessionId;
      if (sessionId == null) return;
      final reply = await _apiService.askQuestion(
        QuestionRequest(
          sessionId: sessionId,
          question: question,
          language: language,
        ),
      );
      // Stop Session or another question may invalidate this response.
      if (!mounted || generation != _generation || !showingVoiceScreen) return;
      await _ttsService.speak(
        language: reply.language,
        text: reply.answer,
      );
      if (!mounted || generation != _generation || !showingVoiceScreen) return;
      setState(() {
        _voiceMessage =
            '${t('You said:', 'Vous avez dit :')} $question\n'
            '${_usingRealApi ? t('Answer completed. Hold to ask again.', 'Réponse terminée. Maintenez pour poser une autre question.') : t('Demo reply completed. Hold to ask again.', 'Réponse de démonstration terminée. Maintenez pour parler à nouveau.')}';
      });
    } catch (error) {
      if (!mounted || generation != _generation || !showingVoiceScreen) return;
      setState(() {
        _voiceMessage = '${t('Voice error:', 'Erreur vocale :')} $error';
      });
    } finally {
      if (generation == _generation) _finishingQuestion = false;
    }
  }

  // Screen-reader alternative: activate once to listen, again to finish.
  void _accessibilityToggleSpeech() {
    if (_holdingToTalk) {
      _endHold();
    } else {
      _beginHold();
    }
  }

  void _cancelHold() {
    ++_generation;
    _holdingToTalk = false;
    _finishingQuestion = false;
    _touchPointer = null;
    final starting = _startingSpeech;
    _cancelling = () async {
      await starting;
      await _speechService.cancelListening();
    }();
  }

  void stopPreview() {
    ++_sessionEpoch;
    final oldSession = _sessionId;
    _sessionId = null;
    if (oldSession != null) {
      unawaited(_deleteSessionSafely(oldSession));
    }
    _allowPreviewTap = _touchPointer == null;
    _cancelHold();
    _mediaCleanup = _stopMedia();
    unawaited(_mediaCleanup!);
    _holdingToTalk = false;
    _touchPointer = null;

    _ttsService.stop();
    setState(() {
      showingVoiceScreen = false;
      notice = 0;
      _voiceMessage = '';
    });
  }

  @override
  void dispose() {
    ++_sessionEpoch;
    final oldSession = _sessionId;
    _sessionId = null;
    if (oldSession != null) {
      unawaited(_deleteSessionSafely(oldSession));
    }
    _holdingToTalk = false;

    _ttsService.stop();
    _cancelHold();
    final cleanup = _mediaCleanup;
    unawaited(() async {
      if (cleanup != null) await cleanup;
      await _stopMedia();
      await _cameraService.dispose();
    }());
    if (widget.enableLanguageValidation) {
      unawaited(_languageValidator.dispose());
    }
    super.dispose();
  }

  Widget languageButton(String code, String label) {
    final selected = language == code;
    return Expanded(
      child: OutlinedButton(
        onPressed: _holdingToTalk || _finishingQuestion
            ? null
            : () => setState(() => language = code),
        style: OutlinedButton.styleFrom(
          backgroundColor: selected ? Colors.white : const Color(0xFF203358),
          foregroundColor: selected ? navy : Colors.white,
          side: const BorderSide(color: Colors.white70),
          padding: const EdgeInsets.symmetric(vertical: 13),
        ),
        child: Text(label, style: const TextStyle(fontSize: 18)),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final String actionText = showingVoiceScreen
        ? t(
            'HOLD TO TALK\nRELEASE TO FINISH',
            'MAINTENEZ POUR PARLER\nRELÂCHEZ POUR FINIR',
          )
        : t('START LIVE\nSTREAMING', 'DÉMARRER LE\nDIRECT');

    return Scaffold(
      backgroundColor: navy,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              const Icon(Icons.visibility, color: Colors.white, size: 44),
              const SizedBox(height: 4),
              const Text(
                'AI Vision Assistant',
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 27,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Text(
                t(
                  'Your world, described aloud',
                  'Votre monde, décrit à voix haute',
                ),
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white70, fontSize: 15),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  languageButton('en', 'English'),
                  const SizedBox(width: 12),
                  languageButton('fr', 'Français'),
                ],
              ),
const SizedBox(height: 14),

if (showingVoiceScreen && widget.enableCamera) ...[
  CameraPreviewPanel(cameraService: _cameraService),
  const SizedBox(height: 8),
  Text(
    t(
      'LIVE CAMERA',
      'CAMÉRA EN DIRECT',
    ),
    textAlign: TextAlign.center,
    style: const TextStyle(
      color: Colors.white70,
      fontSize: 11,
    ),
  ),
  const SizedBox(height: 10),
],

Expanded(
  child: Semantics(
                  button: showingVoiceScreen,
                  label: showingVoiceScreen
                      ? t(
                          'Hold to talk, release to finish',
                          'Maintenez pour parler, relâchez pour finir',
                        )
                      : t('Start live streaming', 'Démarrer le direct'),
                  hint: showingVoiceScreen
                      ? t(
                          'Keep a finger pressed while speaking. '
                              'For TalkBack: activate once to start and again to stop.',
                          'Gardez le doigt appuyé pour parler. '
                              'Avec TalkBack : activez une fois pour commencer, '
                              'puis encore une fois pour arrêter.',
                        )
                      : t(
                          'Double tap to activate',
                          'Appuyez deux fois pour activer',
                        ),
                  onTap: showingVoiceScreen ? _accessibilityToggleSpeech : null,
                  child: ExcludeSemantics(
                    excluding: showingVoiceScreen,
                    child: Listener(
                      onPointerDown:
                          showingVoiceScreen &&
                              !MediaQuery.of(context).accessibleNavigation
                          ? (event) {
                              if (_touchPointer != null) return;
                              _touchPointer = event.pointer;
                              _beginHold();
                            }
                          : (event) {
                              _allowPreviewTap = true;
                            },
                      onPointerUp:
                          showingVoiceScreen &&
                              !MediaQuery.of(context).accessibleNavigation
                          ? (event) {
                              if (_touchPointer != event.pointer) return;
                              _touchPointer = null;
                              _endHold();
                            }
                          : (event) {
                              Future.microtask(() => _allowPreviewTap = true);
                            },
                      onPointerCancel:
                          showingVoiceScreen &&
                              !MediaQuery.of(context).accessibleNavigation
                          ? (event) {
                              if (_touchPointer != event.pointer) return;
                              _touchPointer = null;
                              _cancelHold();
                              setState(
                                () => _voiceMessage = t(
                                  'Recording cancelled. Hold to try again.',
                                  'Enregistrement annulé. Réessayez.',
                                ),
                              );
                            }
                          : null,
                      child: SizedBox(
                        width: double.infinity,
                        child: ElevatedButton(
                          // Touch on the blue area uses pointer down/up above.
                          // TalkBack uses the outer Semantics onTap action.
                          onPressed: showingVoiceScreen ? () {} : startPreview,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: showingVoiceScreen ? blue : green,
                            foregroundColor: Colors.white,
                            padding: const EdgeInsets.all(16),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(28),
                            ),
                          ),
                          // Scale the button content down only if its
                          // translated text exceeds the available height.
                          // This prevents French text overflow while keeping
                          // the existing English button appearance.
                          child: LayoutBuilder(
                            builder: (context, constraints) {
                              return FittedBox(
                                fit: BoxFit.scaleDown,
                                alignment: Alignment.center,
                                child: SizedBox(
                                  width: constraints.maxWidth,
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(
                                        showingVoiceScreen
                                            ? Icons.mic
                                            : Icons.videocam,
                                        size: 76,
                                        color: Colors.white,
                                      ),
                                      const SizedBox(height: 22),
                                      Text(
                                        actionText,
                                        textAlign: TextAlign.center,
                                        style: const TextStyle(
                                          fontSize: 29,
                                          fontWeight: FontWeight.bold,
                                          height: 1.15,
                                        ),
                                      ),
                                      const SizedBox(height: 18),
                                      Text(
                                        showingVoiceScreen
                                            ? t(
                                                _usingRealApi
                                                    ? 'Press and hold to speak. Release to hear the answer.'
                                                    : 'Press and hold to speak. Release to hear a demo reply.',
                                                _usingRealApi
                                                    ? 'Maintenez pour parler. Relâchez pour entendre la réponse.'
                                                    : 'Maintenez pour parler. Relâchez pour entendre une réponse de démonstration.',
                                              )
                                            : t(
                                                _usingRealApi
                                                    ? 'Tap to start the camera session'
                                                    : 'Tap to open the camera session demo',
                                                _usingRealApi
                                                    ? 'Touchez pour démarrer la session caméra'
                                                    : 'Touchez pour ouvrir la démo caméra',
                                              ),
                                        textAlign: TextAlign.center,
                                        style: const TextStyle(fontSize: 16),
                                      ),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Semantics(
                liveRegion: true,
                child: Text(
                  status,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Colors.white, fontSize: 15),
                ),
              ),
              if (showingVoiceScreen) ...[
                const SizedBox(height: 4),
                TextButton.icon(
                  onPressed: stopPreview,
                  icon: const Icon(Icons.stop_circle_outlined),
                  label: Text(t('Stop Session', 'Arrêter la session')),
                  style: TextButton.styleFrom(foregroundColor: Colors.white),
                ),
              ],
              const SizedBox(height: 6),
              Text(
                t(
                  _usingRealApi
                      ? 'AI VISION ASSISTANT'
                      : 'MOCK ANSWERS — CAMERA STREAM TEST TO YOUR LAPTOP',
                  _usingRealApi
                      ? 'ASSISTANT DE VISION IA'
                      : 'RÉPONSES SIMULÉES — TEST VIDÉO VERS VOTRE PC',
                ),
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white70, fontSize: 11),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
