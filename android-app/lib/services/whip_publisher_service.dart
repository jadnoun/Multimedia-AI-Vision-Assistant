
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';

class WhipPublisherService {
  WhipPublisherService({
    required this.whipUrl,
  });

  final String whipUrl;

  RTCPeerConnection? _peerConnection;
  Uri? _sessionUri;

  bool get isPublishing => _sessionUri != null;

  Future<void> start(MediaStream cameraStream) async {
    if (_peerConnection != null) {
      throw StateError('WHIP publisher already started');
    }

    if (cameraStream.getVideoTracks().isEmpty) {
      throw StateError('No camera video track available');
    }

    final peer = await createPeerConnection({
      'iceServers': <Map<String, dynamic>>[],
      'sdpSemantics': 'unified-plan',
    });

    _peerConnection = peer;

    try {
      final iceComplete = Completer<void>();

      peer.onIceGatheringState = (state) {
        if (state ==
                RTCIceGatheringState
                    .RTCIceGatheringStateComplete &&
            !iceComplete.isCompleted) {
          iceComplete.complete();
        }
      };

      peer.onConnectionState = (state) {
        debugPrint('WHIP: Connection state: $state');
      };

      for (final track in cameraStream.getVideoTracks()) {
        await peer.addTrack(track, cameraStream);
      }

      final offer = await peer.createOffer();
      await peer.setLocalDescription(offer);

      // Wait for ICE candidates before sending the SDP.
      if (peer.iceGatheringState !=
          RTCIceGatheringState.RTCIceGatheringStateComplete) {
        await iceComplete.future.timeout(
          const Duration(seconds: 15),
        );
      }

      final localDescription =
          await peer.getLocalDescription();

      final sdp = localDescription?.sdp;
      if (sdp == null || sdp.isEmpty) {
        throw StateError('WHIP: Local SDP is empty');
      }

      final client = HttpClient()
        ..connectionTimeout = const Duration(seconds: 10);

      try {
        final endpoint = Uri.parse(whipUrl);
        final request = await client.postUrl(endpoint);

        request.headers.contentType =
            ContentType('application', 'sdp');
        request.write(sdp);

        final response = await request.close();
        final answer = await response
            .transform(utf8.decoder)
            .join();

        if (response.statusCode != HttpStatus.created) {
          throw HttpException(
            'WHIP server returned '
            '${response.statusCode}: $answer',
          );
        }

        final location =
            response.headers.value(HttpHeaders.locationHeader);

        if (location == null || location.isEmpty) {
          throw StateError(
            'WHIP server did not return a session URL',
          );
        }

        _sessionUri = endpoint.resolve(location);

        await peer.setRemoteDescription(
          RTCSessionDescription(answer, 'answer'),
        );

        debugPrint('WHIP: SDP negotiation completed');
      } finally {
        client.close();
      }
    } catch (error) {
      debugPrint('WHIP ERROR: $error');
      await stop();
      rethrow;
    }
  }

  Future<void> stop() async {
    final sessionUri = _sessionUri;
    _sessionUri = null;

    if (sessionUri != null) {
      final client = HttpClient();

      try {
        final request = await client.deleteUrl(sessionUri);
        final response = await request.close();
        await response.drain<void>();
      } catch (error) {
        debugPrint('WHIP: Session cleanup error: $error');
      } finally {
        client.close(force: true);
      }
    }

    final peer = _peerConnection;
    _peerConnection = null;

    if (peer != null) {
      await peer.close();
      await peer.dispose();
    }

    // Do not stop the camera tracks here.
    // CameraStreamingService owns them.
    debugPrint('WHIP: Publisher stopped');
  }
}
