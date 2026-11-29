
import 'package:flutter/foundation.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';

class CameraStreamingService {
  final RTCVideoRenderer renderer = RTCVideoRenderer();

  MediaStream? _localStream;
  bool _initialized = false;

  MediaStream? get localStream => _localStream;
  bool get isCapturing => _localStream != null;

  Future<void> initialize() async {
    if (_initialized) return;

    await renderer.initialize();
    _initialized = true;

    debugPrint('CAMERA: Renderer initialized');
  }

  Future<void> startCamera() async {
    await initialize();

    if (_localStream != null) return;

    try {
      final stream = await navigator.mediaDevices.getUserMedia({
        'audio': false,
        'video': {
          'facingMode': 'environment',
          'width': {'ideal': 640},
          'height': {'ideal': 480},
          'frameRate': {'ideal': 15},
        },
      });

      _localStream = stream;
      renderer.srcObject = stream;

      debugPrint(
        'CAMERA: Started, video tracks=${stream.getVideoTracks().length}',
      );
    } catch (error) {
      debugPrint('CAMERA ERROR: $error');
      rethrow;
    }
  }

  Future<void> stopCamera() async {
    final stream = _localStream;
    _localStream = null;

    if (_initialized) {
      renderer.srcObject = null;
    }

    if (stream != null) {
      for (final track in stream.getTracks()) {
        await track.stop();
      }

      await stream.dispose();
    }

    debugPrint('CAMERA: Stopped');
  }

  Future<void> dispose() async {
    await stopCamera();

    if (_initialized) {
      await renderer.dispose();
      _initialized = false;
    }
  }
}
