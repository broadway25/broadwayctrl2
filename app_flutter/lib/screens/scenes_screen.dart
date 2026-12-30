import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../state.dart';

class ScenesScreen extends ConsumerWidget {
  const ScenesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scenes = ref.watch(scenesProvider);
    return RefreshIndicator(
      onRefresh: () async => ref.invalidate(scenesProvider),
      child: scenes.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => ListView(children: [Center(child: Text('Error: $e'))]),
        data: (list) {
          if (list.isEmpty) {
            return ListView(
              children: const [
                SizedBox(height: 80),
                Center(child: Text('No scenes yet')),
              ],
            );
          }
          return ListView(
            padding: const EdgeInsets.all(12),
            children: [
              for (final s in list)
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.auto_awesome),
                    title: Text(s.name),
                    trailing: FilledButton(
                      onPressed: s.id == null
                          ? null
                          : () async {
                              try {
                                await ref.read(apiProvider).applyScene(s.id!);
                                if (context.mounted) {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    SnackBar(content: Text('Applied "${s.name}"')),
                                  );
                                }
                              } catch (e) {
                                if (context.mounted) {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    SnackBar(content: Text('Failed: $e')),
                                  );
                                }
                              }
                            },
                      child: const Text('Apply'),
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}
