using System;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Threading;

public class FixtureWindow {
    [STAThread]
    public static void Main(string[] args) {
        var win = new Window { Title = "WeChat MCP synthetic UI test", Width = 360, Height = 190,
            ShowInTaskbar = true, WindowStartupLocation = WindowStartupLocation.CenterScreen };
        var box = new StackPanel { Margin = new Thickness(10) };
        var title = new TextBlock { Text = "Synthetic Test Room" };
        var id = new TextBlock { Text = "fixture-room-01" };
        var edit = new TextBox();
        var send = new Button { Content = "Record synthetic receipt" };
        AutomationProperties.SetAutomationId(title,"FixtureRecipient");
        AutomationProperties.SetAutomationId(id,"FixtureIdentity");
        AutomationProperties.SetAutomationId(edit,"FixtureEditor");
        AutomationProperties.SetAutomationId(send,"FixtureSend");
        AutomationProperties.SetName(title,title.Text);
        AutomationProperties.SetName(id,id.Text);
        box.Children.Add(title); box.Children.Add(id); box.Children.Add(edit); box.Children.Add(send);
        win.Content = box;
        send.Click += delegate { File.WriteAllText(args[1],edit.Text); win.Close(); };
        win.Topmost = true;
        win.ContentRendered += delegate { win.Activate(); File.WriteAllText(args[0],"ready"); };
        var timer = new DispatcherTimer { Interval=TimeSpan.FromSeconds(45) };
        timer.Tick += delegate { win.Close(); };
        timer.Start();
        new Application().Run(win);
    }
}
