import 'package:flutter_test/flutter_test.dart';
import 'package:guiyin_mobile/core/material_compat.dart';
import 'package:guiyin_mobile/features/conversation/evidence_sheet.dart';

void main() {
  testWidgets('shows all excerpts and notices missing sources', (tester) async {
    Future<void> render(int length) async {
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(
          body: EvidenceSheet(
            count: 4,
            rows: Future.value(List.generate(
                length, (i) => {'title': '资料$i', 'excerpt': '片段$i'})),
          ),
        ),
      ));
      await tester.pumpAndSettle();
    }

    await render(4);
    expect(find.text('片段3'), findsOneWidget);
    await render(0);
    expect(find.textContaining('当前不可见'), findsOneWidget);
    expect(find.text('片段3'), findsNothing);
  });
}
