import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../state.dart';
import 'zones_screen.dart';
import 'music_screen.dart';
import 'scenes_screen.dart';
import 'power_screen.dart';

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});
  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  int _index = 0;

  static const _tabs = [
    ZonesScreen(),
    ScenesScreen(),
    MusicScreen(),
    PowerScreen(),
  ];

  @override
  Widget build(BuildContext context) {
    final live = ref.watch(systemStateProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Lync6'),
        actions: [
          // Live connection dot.
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: Icon(Icons.circle,
                size: 12,
                color: live.hasValue ? Colors.greenAccent : Colors.orangeAccent),
          ),
          IconButton(
            icon: const Icon(Icons.settings),
            onPressed: () => _editBaseUrl(context),
          ),
        ],
      ),
      body: _tabs[_index],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.speaker), label: 'Zones'),
          NavigationDestination(icon: Icon(Icons.auto_awesome), label: 'Scenes'),
          NavigationDestination(icon: Icon(Icons.music_note), label: 'Music'),
          NavigationDestination(icon: Icon(Icons.power_settings_new), label: 'Power'),
        ],
      ),
    );
  }

  Future<void> _editBaseUrl(BuildContext context) async {
    final current = ref.read(baseUrlProvider);
    final ctrl = TextEditingController(text: current);
    final url = await showDialog<String>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Controller URL'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(hintText: 'http://10.101.9.141:8000'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.pop(c, ctrl.text), child: const Text('Save')),
        ],
      ),
    );
    if (url != null && url.isNotEmpty) {
      await ref.read(baseUrlProvider.notifier).set(url);
      ref.invalidate(systemStateProvider);
      ref.invalidate(configProvider);
    }
  }
}
