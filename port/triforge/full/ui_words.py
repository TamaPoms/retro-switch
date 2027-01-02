"""The mods' texts translated where Triforge's menus measure and draw text (ModWords.cs, put beside UiPainter.cs): what a mod gives
(a menu's line, an option, a notice) goes through UiPainter's Text, Measure, Wrap, Paragraph, Ellipsis. Inside them the pieces of a
text being cut into lines are measured as they are (MeasureAsIs), not looked up again.
And in the game's text boxes: TextRegistry's Prepare, which every text a mod has the game show goes through.
Usage: ui_words.py <Triforge's src folder>"""
import os
import shutil
import sys

src = sys.argv[1]
ui = os.path.join(src, 'Triforge.Presentation', 'Ui')
p = os.path.join(ui, 'UiPainter.cs')
s = open(p, encoding='utf-8').read()


def once(a, b, count=1):
    global s
    n = s.count(a)
    if n != count:
        sys.exit(f'ui_words: {n} times (not {count}) in {os.path.basename(p)}: {a!r}')
    s = s.replace(a, b)


once('''    public Vector2 Measure(string text, UiTextSize size)
    {
        var f = FontOf(text ??= "", size, out float scale);''',
     '''    public Vector2 Measure(string text, UiTextSize size) => MeasureAsIs(ModWords.Say(text), size);

    // (a text as it is: the pieces of one being cut into lines)
    private Vector2 MeasureAsIs(string text, UiTextSize size)
    {
        var f = FontOf(text ??= "", size, out float scale);''')
once('''    public float Text(string text, float x, float y, Color color, UiTextSize size = UiTextSize.Normal)
    {
        if (string.IsNullOrEmpty(text))''',
     '''    public float Text(string text, float x, float y, Color color, UiTextSize size = UiTextSize.Normal) =>
        TextAsIs(ModWords.Say(text), x, y, color, size);

    private float TextAsIs(string text, float x, float y, Color color, UiTextSize size)
    {
        if (string.IsNullOrEmpty(text))''')
once('''    public float Text(string text, float x, float y, Color color, UiTextSize size, float zoom)
    {
''', '''    public float Text(string text, float x, float y, Color color, UiTextSize size, float zoom)
    {
        text = ModWords.Say(text);
''')
once('''    public float TextCentered(string text, float cx, float y, Color color, UiTextSize size, float zoom)
    {
''', '''    public float TextCentered(string text, float cx, float y, Color color, UiTextSize size, float zoom)
    {
        text = ModWords.Say(text);
''')
once('''            Text(lines[i], x, y + i * lh, color, size);''', '''            TextAsIs(lines[i], x, y + i * lh, color, size);''')
once('''    public List<string> Wrap(string text, float width, UiTextSize size, int maxLines = int.MaxValue)
    {
''', '''    public List<string> Wrap(string text, float width, UiTextSize size, int maxLines = int.MaxValue)
    {
        text = ModWords.Say(text);
''')
once('''        while (word.Length > 12 && Measure(word, size).X > width)''', '''        while (word.Length > 12 && MeasureAsIs(word, size).X > width)''')
once('''            while (n + 1 < word.Length && Measure(word[..(n + 1)], size).X <= width)''',
     '''            while (n + 1 < word.Length && MeasureAsIs(word[..(n + 1)], size).X <= width)''')
once('''                if (cur.Length != 0 && Measure(next, size).X > width)''', '''                if (cur.Length != 0 && MeasureAsIs(next, size).X > width)''')
once('''    public string Ellipsis(string text, float width, UiTextSize size)
    {
        text ??= "";
        if (Measure(text, size).X <= width)
            return text;
        while (text.Length > 1 && Measure(text + "…", size).X > width)''',
     '''    public string Ellipsis(string text, float width, UiTextSize size)
    {
        text = ModWords.Say(text) ?? "";
        if (MeasureAsIs(text, size).X <= width)
            return text;
        while (text.Length > 1 && MeasureAsIs(text + "…", size).X > width)''')
open(p, 'w', encoding='utf-8').write(s)
# the game's text boxes: what a mod has the game say (Cutscene.Say, registered texts, ModImage.Text) goes through Prepare
p = os.path.join(src, 'Triforge.Api', 'Services', 'TextRegistry.Font.cs')
s = open(p, encoding='utf-8').read()
once('''    internal string Prepare(string text)
    {
''', '''    internal string Prepare(string text)
    {
        text = global::Triforge.Presentation.Ui.ModWords.Say(text);
''')
open(p, 'w', encoding='utf-8').write(s)
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ModWords.cs'), os.path.join(ui, 'ModWords.cs'))
print('ui_words: the mods\' texts looked up in UiPainter')
