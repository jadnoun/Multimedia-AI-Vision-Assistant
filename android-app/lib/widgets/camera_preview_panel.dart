
import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';

import '../services/camera_streaming_service.dart';

class CameraPreviewPanel extends StatefulWidget {
  const CameraPreviewPanel({
    super.key,
    this.cameraService,
  });

  // Optional shared camera service.
  // Without one, the widget behaves exactly as before.
  final CameraStreamingService? cameraService;

  @override
  State<CameraPreviewPanel> createState() =>
      _CameraPreviewPanelState();
}

class _CameraPreviewPanelState
    extends State<CameraPreviewPanel> {
  late final CameraStreamingService _camera;
  late final bool _ownsCamera;

  Future<void>? _starting;
  bool _ready = false;
  String? _error;

  @override
  void initState() {
    super.initState();

    _ownsCamera = widget.cameraService == null;
    _camera =
        widget.cameraService ?? CameraStreamingService();

    _starting = _startCamera();
  }

  Future<void> _startCamera() async {
    try {
      await _camera.startCamera();

      if (!mounted) return;

      setState(() {
        _ready = true;
        _error = null;
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        _error = error.toString();
      });
    }
  }

  @override
  void dispose() {
    // Dispose the camera only if this widget created it.
    // A shared camera will be managed by its parent.
    if (_ownsCamera) {
      final starting = _starting;

      unawaited(() async {
        try {
          await starting;
        } finally {
          await _camera.dispose();
        }
      }());
    }

    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 170,
      width: double.infinity,
      decoration: BoxDecoration(
        color: const Color(0xFF142747),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white38),
      ),
      clipBehavior: Clip.antiAlias,
      child: _error != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(
                  'Camera unavailable: $_error',
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    color: Colors.white,
                  ),
                ),
              ),
            )
          : !_ready
          ? const Center(
              child: Column(
                mainAxisAlignment:
                    MainAxisAlignment.center,
                children: [
                  CircularProgressIndicator(),
                  SizedBox(height: 12),
                  Text(
                    'Starting camera...',
                    style: TextStyle(
                      color: Colors.white,
                    ),
                  ),
                ],
              ),
            )
          : RTCVideoView(
              _camera.renderer,
              objectFit:
                  RTCVideoViewObjectFit
                      .RTCVideoViewObjectFitCover,
              mirror: false,
            ),
    );
  }
}
