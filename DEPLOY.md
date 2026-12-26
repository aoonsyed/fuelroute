# Deploy guide

Pick one way. Both end with a public GitHub repo and a live API.

## Way 1: one command

1. Install [Git](https://git-scm.com/downloads), [GitHub CLI](https://cli.github.com) and [Node.js](https://nodejs.org).
2. Unzip the project, open **Git Bash** in the `fuelroute` folder and run `bash deploy.sh`
3. Sign in to GitHub and Vercel when the browser opens, and accept the default answers.

## Way 2: in the browser

1. On GitHub choose **New repository**, name it `fuelroute`, choose **Public**, leave everything else empty, create it.
2. In Git Bash, inside the `fuelroute` folder:

   ```bash
   git init -b main
   git add -A
   git commit -m "Fuel route API with Django"
   git remote add origin https://github.com/YOUR_USERNAME/fuelroute.git
   git push -u origin main
   ```

3. On [vercel.com/new](https://vercel.com/new) import the repo. Change nothing, `vercel.json` has the settings. Press **Deploy**.

## Check it

1. Open the live address and plan Chicago, IL to Dallas, TX. You should see the route, numbered stops and a total.
2. In Postman open the collection, **Variables**, set `base_url` to the live address, and run all seven requests.
   On the live address request 2 may still make one routing call, when Vercel answers from a second copy of the app.

## If something is wrong

| You see | Do this |
| --- | --- |
| "Bad Request (400)" page | You use your own domain. Add it to `DJANGO_ALLOWED_HOSTS` in Vercel, Settings, Environment Variables, then redeploy. |
| "The routing service is not available now" | Both free servers are busy. Try again in a minute. |
| Vercel asks for a login on the live link | Vercel, Settings, Deployment Protection, turn off Vercel Authentication for production. |
| Build failed | Send the last 30 lines of the build log to whoever is helping you. |
