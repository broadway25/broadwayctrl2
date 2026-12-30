import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'screens/home.dart';

void main() => runApp(const ProviderScope(child: Lync6App()));

class Lync6App extends StatelessWidget {
  const Lync6App({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Lync6',
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF3F6FB0),
        brightness: Brightness.light,
        useMaterial3: true,
      ),
      darkTheme: ThemeData(
        colorSchemeSeed: const Color(0xFF3F6FB0),
        brightness: Brightness.dark,
        useMaterial3: true,
      ),
      home: const HomeScreen(),
    );
  }
}
