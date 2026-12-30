import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'models.dart';

/// Controller base URL, persisted locally. Defaults to the Pi on the home LAN;
/// change it in-app (gear icon). mDNS alternative: http://RASP-SER01.local:8000
final baseUrlProvider = StateNotifierProvider<BaseUrlNotifier, String>((ref) {
  return BaseUrlNotifier();
});

class BaseUrlNotifier extends StateNotifier<String> {
  BaseUrlNotifier() : super('http://10.101.9.141:8000') {
    _load();
  }
  Future<void> _load() async {
    final prefs = await SharedPreferences.getInstance();
    final v = prefs.getString('baseUrl');
    if (v != null && v.isNotEmpty) state = v;
  }

  Future<void> set(String url) async {
    state = url;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('baseUrl', url);
  }
}

final apiProvider = Provider<Api>((ref) => Api(ref.watch(baseUrlProvider)));

/// Config (zone + input names) loaded once from the controller.
final configProvider = FutureProvider<Map<String, dynamic>>((ref) async {
  return ref.watch(apiProvider).getConfig();
});

/// Live system state: seeds from REST, then follows the WebSocket stream and
/// auto-reconnects.
final systemStateProvider = StreamProvider<SystemState>((ref) async* {
  final api = ref.watch(apiProvider);
  try {
    yield await api.getState();
  } catch (_) {}
  while (true) {
    try {
      yield* api.stateStream();
    } catch (_) {
      await Future<void>.delayed(const Duration(seconds: 3));
    }
  }
});

final scenesProvider = FutureProvider<List<Scene>>((ref) async {
  return ref.watch(apiProvider).listScenes();
});
