import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:web_socket_channel/web_socket_channel.dart';

import 'models.dart';

/// Raised when a power change is locked out by the debounce window (HTTP 429).
class PowerLockedException implements Exception {
  final int retryAfter;
  PowerLockedException(this.retryAfter);
  @override
  String toString() => 'Power locked; retry in ${retryAfter}s';
}

class Api {
  Api(this.baseUrl);
  final String baseUrl; // e.g. http://10.101.9.141:8000 or http://RASP-SER01.local:8000

  Uri _u(String path) => Uri.parse('$baseUrl$path');

  Future<SystemState> getState() async {
    final r = await http.get(_u('/api/state'));
    return SystemState.fromJson(jsonDecode(r.body) as Map<String, dynamic>);
  }

  Future<Map<String, dynamic>> getConfig() async {
    final r = await http.get(_u('/api/config'));
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<void> _put(String path, Map<String, dynamic> body) async {
    final r = await http.put(_u(path),
        headers: {'content-type': 'application/json'}, body: jsonEncode(body));
    if (r.statusCode >= 400) {
      throw Exception('PUT $path -> ${r.statusCode}: ${r.body}');
    }
  }

  Future<void> setPower(String zone, bool on) => _put('/api/zones/$zone/power', {'on': on});
  Future<void> setSource(String zone, String source) =>
      _put('/api/zones/$zone/source', {'source': source});
  Future<void> setVolume(String zone, int volume) =>
      _put('/api/zones/$zone/volume', {'volume': volume});
  Future<void> setMute(String zone, bool on) => _put('/api/zones/$zone/mute', {'on': on});

  /// Mute (or unmute) every zone at once (HTD zone 0 = all).
  Future<void> setMuteAll(bool on) => _put('/api/zones/all/mute', {'on': on});

  Future<List<Scene>> listScenes() async {
    final r = await http.get(_u('/api/scenes'));
    return (jsonDecode(r.body) as List)
        .map((e) => Scene.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<void> applyScene(String id) async {
    final r = await http.post(_u('/api/scenes/$id/apply'));
    if (r.statusCode >= 400) throw Exception('apply scene ${r.statusCode}');
  }

  /// Rescan the music library (mpc update) so new folders/files are indexed.
  Future<void> rescanLibrary() async {
    final r = await http.post(_u('/api/music/rescan'))
        .timeout(const Duration(seconds: 8));
    if (r.statusCode >= 400) throw Exception('rescan ${r.statusCode}: ${r.body}');
  }

  /// List subfolders under [path] (relative to the music library root).
  Future<Map<String, dynamic>> listFolders([String path = '']) async {
    final r = await http.get(_u('/api/music/folders?path=${Uri.encodeQueryComponent(path)}'))
        .timeout(const Duration(seconds: 6));
    if (r.statusCode >= 400) throw Exception('folders ${r.statusCode}: ${r.body}');
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  /// Queue and play everything under [folder]; clears the queue by default.
  Future<Map<String, dynamic>> playFolder(String folder, {bool replace = true}) async {
    final r = await http.post(_u('/api/music/play-folder'),
        headers: {'content-type': 'application/json'},
        body: jsonEncode({'folder': folder, 'replace': replace}));
    if (r.statusCode >= 400) throw Exception('play-folder ${r.statusCode}: ${r.body}');
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<NowPlaying> getNowPlaying() async {
    final r = await http.get(_u('/api/music/now-playing'))
        .timeout(const Duration(seconds: 4));
    if (r.statusCode >= 400) throw Exception('now-playing ${r.statusCode}');
    return NowPlaying.fromJson(jsonDecode(r.body) as Map<String, dynamic>);
  }

  Future<void> musicTransport(String action) async {
    final r = await http.post(_u('/api/music/transport/$action'));
    if (r.statusCode >= 400) throw Exception('transport ${r.statusCode}');
  }

  Future<void> selectMusicSource(String source) =>
      _put('/api/music/source', {'source': source});

  /// Debounced amp power. Throws [PowerLockedException] on 429.
  Future<PowerState> setAmpPower(bool on) async {
    final r = await http.put(_u('/api/power'),
        headers: {'content-type': 'application/json'}, body: jsonEncode({'on': on}));
    if (r.statusCode == 429) {
      final retry = int.tryParse(r.headers['retry-after'] ?? '') ?? 0;
      throw PowerLockedException(retry);
    }
    if (r.statusCode >= 400) throw Exception('power ${r.statusCode}: ${r.body}');
    return PowerState.fromJson(jsonDecode(r.body) as Map<String, dynamic>);
  }

  /// Current deployed version (git branch/commit/subject).
  Future<Map<String, dynamic>> getVersion() async {
    final r = await http.get(_u('/api/system/version'));
    if (r.statusCode >= 400) throw Exception('version ${r.statusCode}');
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  /// Pull latest code and restart the controller. Returns once the update has
  /// been launched; the connection will drop and reconnect a few seconds later.
  Future<void> updateAndRestart() async {
    final r = await http.post(_u('/api/system/update'))
        .timeout(const Duration(seconds: 10));
    if (r.statusCode >= 400) {
      throw Exception('update ${r.statusCode}: ${r.body}');
    }
  }

  /// Live state stream over WebSocket. Emits a SystemState on every push.
  Stream<SystemState> stateStream() {
    final wsUrl = baseUrl.replaceFirst('http', 'ws') + '/api/ws';
    final channel = WebSocketChannel.connect(Uri.parse(wsUrl));
    return channel.stream.map((event) {
      final msg = jsonDecode(event as String) as Map<String, dynamic>;
      return SystemState.fromJson(msg['data'] as Map<String, dynamic>);
    });
  }
}
