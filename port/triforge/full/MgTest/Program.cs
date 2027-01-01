// MonoGame on the Switch 2: what Triforge needs of it, checked one by one before Triforge itself runs.
//   the picture: 1920x1080, a colour that changes, a square that moves (smooth if every frame is drawn), SpriteBatch
//   the buttons: a box lights up for each one held (A B X Y, L R ZL ZR, - +, the crosses), a dot follows each stick;
//     below them, a box for each button of the raw joystick (gold when held), to tell a missing mapping from no input
//   the sound: A plays a note (SoundEffect, through OpenAL); B a lower one
//   the log (logs/mono.txt): each step, then the frames per second every 2 seconds
// L + R + plus: quit.
using System;
using System.Diagnostics;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Audio;
using Microsoft.Xna.Framework.Graphics;
using Microsoft.Xna.Framework.Input;

internal sealed class MgTest : Game
{
    readonly GraphicsDeviceManager graphics;
    SpriteBatch batch;
    Texture2D white;
    SoundEffect high, low;
    GamePadState before;
    bool rawBefore;
    ButtonState[] rawButtons;
    int frames;
    readonly Stopwatch clock = Stopwatch.StartNew();
    double lastReport;

    MgTest()
    {
        graphics = new GraphicsDeviceManager(this)
        {
            PreferredBackBufferWidth = 1920, PreferredBackBufferHeight = 1080, IsFullScreen = true,
            SynchronizeWithVerticalRetrace = true,
        };
        IsFixedTimeStep = false;
    }

    protected override void LoadContent()
    {
        Console.WriteLine($"MGTEST device: {GraphicsDevice.Adapter.Description} {GraphicsDevice.PresentationParameters.BackBufferWidth}x{GraphicsDevice.PresentationParameters.BackBufferHeight} {GraphicsDevice.GraphicsProfile}");
        batch = new SpriteBatch(GraphicsDevice);
        white = new Texture2D(GraphicsDevice, 1, 1);
        white.SetData(new[] { Color.White });
        Console.WriteLine("MGTEST SpriteBatch ready");
        try
        {
            high = Tone(880);
            low = Tone(440);
            Console.WriteLine("MGTEST sound ready");
        }
        catch (Exception e)
        {
            Console.WriteLine("MGTEST sound failed " + e);
        }
    }

    static SoundEffect Tone(double hz)
    {
        const int rate = 48000;
        var data = new byte[rate / 4 * 2];
        for (int i = 0; i < data.Length / 2; i++)
        {
            double fade = 1 - (double)i / (data.Length / 2);
            short v = (short)(Math.Sin(2 * Math.PI * hz * i / rate) * 12000 * fade);
            data[2 * i] = (byte)v;
            data[2 * i + 1] = (byte)(v >> 8);
        }
        return new SoundEffect(data, rate, AudioChannels.Mono);
    }

    protected override void Update(GameTime time)
    {
        var pad = GamePad.GetState(PlayerIndex.One);
        if (pad.Buttons.Start == ButtonState.Pressed && pad.Buttons.LeftShoulder == ButtonState.Pressed && pad.Buttons.RightShoulder == ButtonState.Pressed)
        {
            Console.WriteLine("MGTEST quit");
            Exit();
        }
        if (pad.Buttons.A == ButtonState.Pressed && before.Buttons.A == ButtonState.Released)
            high?.Play();
        if (pad.Buttons.B == ButtonState.Pressed && before.Buttons.B == ButtonState.Released)
            low?.Play();
        var raw = Joystick.GetState(0);
        if (raw.IsConnected != rawBefore)
        {
            var caps = Joystick.GetCapabilities(0);
            Console.WriteLine($"MGTEST joystick 0 connected={raw.IsConnected} '{caps.DisplayName}' buttons={caps.ButtonCount} axes={caps.AxisCount} gamepad={caps.IsGamepad}");
            rawBefore = raw.IsConnected;
        }
        rawButtons = raw.IsConnected ? raw.Buttons : null;
        if (pad.IsConnected != before.IsConnected)
            Console.WriteLine($"MGTEST pad connected={pad.IsConnected} {GamePad.GetCapabilities(PlayerIndex.One).DisplayName}");
        before = pad;
        base.Update(time);
    }

    void Box(int x, int y, int w, int h, Color c) => batch.Draw(white, new Rectangle(x, y, w, h), c);

    protected override void Draw(GameTime time)
    {
        double t = clock.Elapsed.TotalSeconds;
        GraphicsDevice.Clear(new Color((float)(0.15 + 0.1 * Math.Sin(t)), 0.12f, (float)(0.25 + 0.1 * Math.Cos(t * 0.7))));
        var p = before;
        batch.Begin();
        // the moving square: smooth if each frame is shown
        Box((int)(960 + 700 * Math.Sin(t * 2)) - 40, 120, 80, 80, Color.Orange);
        var buttons = new[]
        {
            p.Buttons.A, p.Buttons.B, p.Buttons.X, p.Buttons.Y, p.Buttons.LeftShoulder, p.Buttons.RightShoulder,
            p.Triggers.Left > 0.5f ? ButtonState.Pressed : ButtonState.Released, p.Triggers.Right > 0.5f ? ButtonState.Pressed : ButtonState.Released,
            p.Buttons.Back, p.Buttons.Start, p.DPad.Up, p.DPad.Down, p.DPad.Left, p.DPad.Right, p.Buttons.LeftStick, p.Buttons.RightStick,
        };
        for (int i = 0; i < buttons.Length; i++)
            Box(160 + i * 100, 400, 80, 80, buttons[i] == ButtonState.Pressed ? Color.LimeGreen : new Color(40, 50, 70));
        // the raw joystick (SDL's, without the game controller mapping): one box per button it reports
        for (int i = 0; rawButtons != null && i < rawButtons.Length && i < 28; i++)
            Box(60 + i * 64, 520, 52, 52, rawButtons[i] == ButtonState.Pressed ? Color.Gold : new Color(50, 40, 30));
        Box(460, 600, 400, 400, new Color(30, 38, 54));
        Box(1060, 600, 400, 400, new Color(30, 38, 54));
        Box((int)(660 + 180 * p.ThumbSticks.Left.X) - 15, (int)(800 - 180 * p.ThumbSticks.Left.Y) - 15, 30, 30, Color.White);
        Box((int)(1260 + 180 * p.ThumbSticks.Right.X) - 15, (int)(800 - 180 * p.ThumbSticks.Right.Y) - 15, 30, 30, Color.White);
        batch.End();
        base.Draw(time);
        frames++;
        if (t - lastReport >= 2)
        {
            Console.WriteLine($"MGTEST {frames / (t - lastReport):0.0} fps, pad connected={before.IsConnected}, joystick buttons={rawButtons?.Length ?? -1}");
            frames = 0;
            lastReport = t;
        }
    }

    static int Main()
    {
        Console.WriteLine("MGTEST start");
        try
        {
            using var game = new MgTest();
            Console.WriteLine("MGTEST game made");
            game.Run();
        }
        catch (Exception e)
        {
            Console.WriteLine("MGTEST failed " + e);
            return 1;
        }
        Console.WriteLine("MGTEST end");
        return 0;
    }
}
