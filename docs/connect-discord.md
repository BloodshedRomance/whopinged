# Show the server name and open messages

Discord's popups name the channel but not the server. If you connect WhoPinged to the Discord app, each ping shows both, such as `My Server > #general`. Double-clicking a ping opens its message in Discord. It works for every server you're in, and you don't need to be an admin.

It's optional, and takes about two minutes. **You only create the Discord application once.** Every computer you use shares it.

## Why you need your own Discord application

Discord only lets an app read notifications if Discord has approved it, or if the person using it owns the app or is one of its invited testers. WhoPinged isn't approved, so you make a free application of your own. It's only a registration. Nothing joins your servers.

## 1. Create the application

Already did this on another computer? Skip to [Add another computer](#add-another-computer).

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and sign in.
2. Click **New Application**, name it **WhoPinged**, agree to the terms and click **Create**.

![The Create a new app form](connect-1-create.png)

## 2. Set it up

1. Open **OAuth2** in the menu on the left.
2. Turn on **Public Client**.
3. Under **Redirects**, click **Add Redirect** and enter exactly `http://localhost`
4. Click **Save Changes**.
5. Copy the **Client ID**. Keep it somewhere handy, because you'll use the same one on your other computers.

![Public Client turned on, with http://localhost as a redirect](connect-2-oauth2.png)

You don't need the client secret. Never share it.

## 3. Connect

1. Make sure the Discord desktop app is running.
2. In WhoPinged, click **Connect to Discord…**, paste the client ID and click **OK**.
3. Discord opens a permission window. Click **Authorize**.

![The WhoPinged window that asks for the client ID](connect-client-id.png)

![Discord's permission window for WhoPinged](connect-3-authorize.png)

In a terminal, `whopinged connect YOUR_CLIENT_ID` does the same.

New pings now show the server. Older ones stay as they were.

## Add another computer

**Don't create another application.** Use the client ID you already have:

1. Install WhoPinged on the other computer and open the Discord desktop app there. Sign in to the same Discord account.
2. In WhoPinged, click **Connect to Discord…** and paste **the same client ID**.
3. Click **Authorize** in Discord on that computer.

Lost the client ID? Open your application in the [Developer Portal](https://discord.com/developers/applications) and copy it from **OAuth2**.

### How the client ID works

The client ID is your application's public ID number. It tells Discord which application is asking, and it's the same on every computer. It isn't a password, and it can't read anything by itself.

Clicking **Authorize** is what gives access. Discord then gives that computer its own private key, which WhoPinged saves there and renews by itself. That's why you click **Authorize** once on each computer, even though the client ID is the same.

| | How many |
|---|---|
| Discord application | One, for all your computers |
| Client ID | One, the same everywhere |
| Click **Authorize** | Once on each computer |

Each computer keeps its own ping history. They don't sync.

## Good to know

- **Friends:** you can invite up to 50 people under **App Testers** in the Developer Portal. They can then use your client ID.
- **What it can do:** Discord says the application can listen to your notifications, but can't read your other messages or send any. A notification includes the text of the message that caused it. WhoPinged throws that away unless you turn on **Save message text**.
- **What it stores:** an access key in WhoPinged's data folder, readable only by your user. It's sent only to Discord.
- **Disconnecting:** click **Disconnect Discord** in WhoPinged. You can also remove it in Discord under **Settings > Authorized Apps**.

## If it doesn't work

- **"Discord isn't running on this computer":** open the desktop app. Discord in a web browser can't do this.
- **Missing or invalid `redirect_uri`:** the redirect has to be exactly `http://localhost`, and saved.
- **`invalid_client`:** turn on **Public Client** and save.

`whopinged doctor` checks each part, and its output is safe to put in a bug report.

---

WhoPinged is an independent project. It is not affiliated with, endorsed by or sponsored by Discord. Discord is a trademark of Discord Inc.
