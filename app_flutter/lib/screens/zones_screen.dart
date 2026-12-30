import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models.dart';
import '../state.dart';

class ZonesScreen extends ConsumerWidget {
  const ZonesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final live = ref.watch(systemStateProvider);
    final config = ref.watch(configProvider);

    return live.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => Center(child: Text('Not connected\n$e', textAlign: TextAlign.center)),
      data: (state) {
        final inputs = config.asData?.value['inputs'] as Map<String, dynamic>? ?? {};
        final zones = state.zones.values.toList()
          ..sort((a, b) => a.zoneId.compareTo(b.zoneId));
        return ListView(
          padding: const EdgeInsets.all(12),
          children: [
            for (final z in zones) _ZoneCard(zone: z, inputs: inputs),
          ],
        );
      },
    );
  }
}

class _ZoneCard extends ConsumerWidget {
  const _ZoneCard({required this.zone, required this.inputs});
  final ZoneState zone;
  final Map<String, dynamic> inputs;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final api = ref.read(apiProvider);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(zone.name.isEmpty ? 'Zone ${zone.zoneId}' : zone.name,
                      style: Theme.of(context).textTheme.titleMedium),
                ),
                IconButton(
                  icon: Icon(zone.mute ? Icons.volume_off : Icons.volume_up),
                  color: zone.mute ? Colors.redAccent : null,
                  onPressed: () => api.setMute(zone.zoneId, !zone.mute),
                ),
                Switch(
                  value: zone.power,
                  onChanged: (v) => api.setPower(zone.zoneId, v),
                ),
              ],
            ),
            Row(
              children: [
                const Text('Source'),
                const SizedBox(width: 12),
                DropdownButton<String>(
                  value: inputs.containsKey(zone.source) ? zone.source : null,
                  hint: const Text('—'),
                  items: [
                    for (final e in inputs.entries)
                      DropdownMenuItem(value: e.key, child: Text(e.value as String)),
                  ],
                  onChanged: (v) {
                    if (v != null) api.setSource(zone.zoneId, v);
                  },
                ),
              ],
            ),
            Row(
              children: [
                const Icon(Icons.volume_down, size: 20),
                Expanded(
                  child: Slider(
                    min: 0,
                    max: 60,
                    divisions: 60,
                    value: (zone.volume ?? 0).toDouble().clamp(0, 60),
                    label: '${zone.volume ?? 0}',
                    onChanged: (_) {}, // live preview handled on release
                    onChangeEnd: (v) {
                      final level = v.round().clamp(1, 60);
                      api.setVolume(zone.zoneId, level);
                    },
                  ),
                ),
                SizedBox(width: 28, child: Text('${zone.volume ?? 0}')),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
