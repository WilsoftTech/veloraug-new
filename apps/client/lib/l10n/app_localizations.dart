import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/intl.dart' as intl;

import 'app_localizations_en.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'l10n/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegate, GlobalCupertinoLocalizations.delegate,
  /// and GlobalWidgetsLocalizations.delegate.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[Locale('en')];

  /// The product's name. Not translated.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG'**
  String get appName;

  /// Navigation destination.
  ///
  /// In en, this message translates to:
  /// **'Home'**
  String get home;

  /// Navigation destination.
  ///
  /// In en, this message translates to:
  /// **'Search'**
  String get search;

  /// Navigation destination and screen heading.
  ///
  /// In en, this message translates to:
  /// **'Account'**
  String get account;

  /// Navigation destination, shown to admins only.
  ///
  /// In en, this message translates to:
  /// **'Admin'**
  String get admin;

  /// No description provided for @loading.
  ///
  /// In en, this message translates to:
  /// **'Loading…'**
  String get loading;

  /// No description provided for @loadingMore.
  ///
  /// In en, this message translates to:
  /// **'Loading more…'**
  String get loadingMore;

  /// No description provided for @tryAgain.
  ///
  /// In en, this message translates to:
  /// **'Try again'**
  String get tryAgain;

  /// No description provided for @back.
  ///
  /// In en, this message translates to:
  /// **'Back'**
  String get back;

  /// No description provided for @cancel.
  ///
  /// In en, this message translates to:
  /// **'Cancel'**
  String get cancel;

  /// No description provided for @save.
  ///
  /// In en, this message translates to:
  /// **'Save'**
  String get save;

  /// No description provided for @saved.
  ///
  /// In en, this message translates to:
  /// **'Saved.'**
  String get saved;

  /// No description provided for @saving.
  ///
  /// In en, this message translates to:
  /// **'Saving…'**
  String get saving;

  /// No description provided for @done.
  ///
  /// In en, this message translates to:
  /// **'Done'**
  String get done;

  /// No description provided for @copy.
  ///
  /// In en, this message translates to:
  /// **'Copy'**
  String get copy;

  /// No description provided for @copied.
  ///
  /// In en, this message translates to:
  /// **'Copied.'**
  String get copied;

  /// No description provided for @refresh.
  ///
  /// In en, this message translates to:
  /// **'Refresh'**
  String get refresh;

  /// No description provided for @remove.
  ///
  /// In en, this message translates to:
  /// **'Remove'**
  String get remove;

  /// No description provided for @required.
  ///
  /// In en, this message translates to:
  /// **'Required.'**
  String get required;

  /// No description provided for @showMore.
  ///
  /// In en, this message translates to:
  /// **'Show more'**
  String get showMore;

  /// No description provided for @seeAll.
  ///
  /// In en, this message translates to:
  /// **'See all'**
  String get seeAll;

  /// Screen reader label for a row's See all.
  ///
  /// In en, this message translates to:
  /// **'See all of {row}'**
  String seeAllOf(String row);

  /// No description provided for @busy.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG is busy right now. Try again in a moment.'**
  String get busy;

  /// No description provided for @unreachable.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t reach VeloraUG. Check your connection and try again.'**
  String get unreachable;

  /// No description provided for @somethingWentWrong.
  ///
  /// In en, this message translates to:
  /// **'Something went wrong. Try again.'**
  String get somethingWentWrong;

  /// No description provided for @notAvailable.
  ///
  /// In en, this message translates to:
  /// **'This isn\'t available.'**
  String get notAvailable;

  /// No description provided for @noApiAddress.
  ///
  /// In en, this message translates to:
  /// **'This version of the app can\'t reach VeloraUG.'**
  String get noApiAddress;

  /// No description provided for @signInNotAccepted.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG didn\'t accept your sign-in. Sign out, then sign in again.'**
  String get signInNotAccepted;

  /// No description provided for @numberBetween.
  ///
  /// In en, this message translates to:
  /// **'Use a whole number from {min} to {max}.'**
  String numberBetween(int min, int max);

  /// No description provided for @tooLong.
  ///
  /// In en, this message translates to:
  /// **'Use {max} characters or fewer.'**
  String tooLong(int max);

  /// No description provided for @password.
  ///
  /// In en, this message translates to:
  /// **'Password'**
  String get password;

  /// No description provided for @showPassword.
  ///
  /// In en, this message translates to:
  /// **'Show password'**
  String get showPassword;

  /// No description provided for @hidePassword.
  ///
  /// In en, this message translates to:
  /// **'Hide password'**
  String get hidePassword;

  /// No description provided for @searchLabel.
  ///
  /// In en, this message translates to:
  /// **'Search titles and VJs'**
  String get searchLabel;

  /// No description provided for @clearSearch.
  ///
  /// In en, this message translates to:
  /// **'Clear search'**
  String get clearSearch;

  /// No description provided for @homeHeading.
  ///
  /// In en, this message translates to:
  /// **'Welcome to VeloraUG'**
  String get homeHeading;

  /// No description provided for @homeIntro.
  ///
  /// In en, this message translates to:
  /// **'Movies and series translated into Luganda by Uganda\'s VJs.'**
  String get homeIntro;

  /// No description provided for @catalogueNotSetUpTitle.
  ///
  /// In en, this message translates to:
  /// **'The catalogue isn\'t set up'**
  String get catalogueNotSetUpTitle;

  /// No description provided for @catalogueNotSetUpMessage.
  ///
  /// In en, this message translates to:
  /// **'This version of the app has no address for VeloraUG\'s service, so it has nothing to show.'**
  String get catalogueNotSetUpMessage;

  /// No description provided for @homeLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load the catalogue'**
  String get homeLoadFailed;

  /// No description provided for @listLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load this list'**
  String get listLoadFailed;

  /// No description provided for @nothingYetTitle.
  ///
  /// In en, this message translates to:
  /// **'Nothing to watch yet'**
  String get nothingYetTitle;

  /// No description provided for @nothingHereTitle.
  ///
  /// In en, this message translates to:
  /// **'Nothing here yet'**
  String get nothingHereTitle;

  /// No description provided for @nothingYetMessage.
  ///
  /// In en, this message translates to:
  /// **'New movies and series will appear here as soon as they are added.'**
  String get nothingYetMessage;

  /// No description provided for @latest.
  ///
  /// In en, this message translates to:
  /// **'Latest'**
  String get latest;

  /// No description provided for @movies.
  ///
  /// In en, this message translates to:
  /// **'Movies'**
  String get movies;

  /// No description provided for @series.
  ///
  /// In en, this message translates to:
  /// **'Series'**
  String get series;

  /// No description provided for @movie.
  ///
  /// In en, this message translates to:
  /// **'Movie'**
  String get movie;

  /// A single series, as on a card or in a list of facts.
  ///
  /// In en, this message translates to:
  /// **'Series'**
  String get seriesBadge;

  /// A row of editions in one language.
  ///
  /// In en, this message translates to:
  /// **'In {language}'**
  String inLanguage(String language);

  /// No description provided for @loadingTitles.
  ///
  /// In en, this message translates to:
  /// **'Loading titles'**
  String get loadingTitles;

  /// No description provided for @loadingVj.
  ///
  /// In en, this message translates to:
  /// **'Loading the VJ'**
  String get loadingVj;

  /// No description provided for @vjNotFoundTitle.
  ///
  /// In en, this message translates to:
  /// **'This VJ isn\'t available'**
  String get vjNotFoundTitle;

  /// No description provided for @vjNotFoundMessage.
  ///
  /// In en, this message translates to:
  /// **'They may have nothing published yet. Go back to find something else to watch.'**
  String get vjNotFoundMessage;

  /// No description provided for @vjLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load this VJ'**
  String get vjLoadFailed;

  /// No description provided for @vjNoBio.
  ///
  /// In en, this message translates to:
  /// **'No biography yet.'**
  String get vjNoBio;

  /// No description provided for @loadingEdition.
  ///
  /// In en, this message translates to:
  /// **'Loading the title'**
  String get loadingEdition;

  /// No description provided for @editionNotFoundTitle.
  ///
  /// In en, this message translates to:
  /// **'This title isn\'t available'**
  String get editionNotFoundTitle;

  /// No description provided for @editionNotFoundMessage.
  ///
  /// In en, this message translates to:
  /// **'It may have been removed from VeloraUG. Go back to find something else to watch.'**
  String get editionNotFoundMessage;

  /// No description provided for @editionLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load this title'**
  String get editionLoadFailed;

  /// No description provided for @editionLabelLink.
  ///
  /// In en, this message translates to:
  /// **'{label}. Opens the VJ\'s page.'**
  String editionLabelLink(String label);

  /// No description provided for @alsoKnownAs.
  ///
  /// In en, this message translates to:
  /// **'Original title: {title}'**
  String alsoKnownAs(String title);

  /// No description provided for @runtimeMinutes.
  ///
  /// In en, this message translates to:
  /// **'{minutes} min'**
  String runtimeMinutes(int minutes);

  /// No description provided for @runtimeHours.
  ///
  /// In en, this message translates to:
  /// **'{hours} h'**
  String runtimeHours(int hours);

  /// No description provided for @runtimeHoursMinutes.
  ///
  /// In en, this message translates to:
  /// **'{hours} h {minutes} min'**
  String runtimeHoursMinutes(int hours, int minutes);

  /// No description provided for @trailer.
  ///
  /// In en, this message translates to:
  /// **'Trailer'**
  String get trailer;

  /// No description provided for @watch.
  ///
  /// In en, this message translates to:
  /// **'Watch'**
  String get watch;

  /// No description provided for @signInToWatchButton.
  ///
  /// In en, this message translates to:
  /// **'Sign in to watch'**
  String get signInToWatchButton;

  /// No description provided for @signInFirst.
  ///
  /// In en, this message translates to:
  /// **'Sign in first'**
  String get signInFirst;

  /// No description provided for @notAvailableHere.
  ///
  /// In en, this message translates to:
  /// **'Not available here'**
  String get notAvailableHere;

  /// No description provided for @comingSoon.
  ///
  /// In en, this message translates to:
  /// **'Coming soon'**
  String get comingSoon;

  /// No description provided for @episodes.
  ///
  /// In en, this message translates to:
  /// **'Episodes'**
  String get episodes;

  /// No description provided for @noEpisodesTitle.
  ///
  /// In en, this message translates to:
  /// **'No episodes yet'**
  String get noEpisodesTitle;

  /// No description provided for @noEpisodesMessage.
  ///
  /// In en, this message translates to:
  /// **'Episodes will appear here as soon as they are added.'**
  String get noEpisodesMessage;

  /// No description provided for @seasonNumber.
  ///
  /// In en, this message translates to:
  /// **'Season {season}'**
  String seasonNumber(int season);

  /// No description provided for @episodeNumber.
  ///
  /// In en, this message translates to:
  /// **'Episode {episode}'**
  String episodeNumber(int episode);

  /// No description provided for @playEpisode.
  ///
  /// In en, this message translates to:
  /// **'Play season {season}, episode {episode}'**
  String playEpisode(int season, int episode);

  /// No description provided for @gettingReady.
  ///
  /// In en, this message translates to:
  /// **'Getting the video ready'**
  String get gettingReady;

  /// No description provided for @couldNotPlay.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t play this'**
  String get couldNotPlay;

  /// No description provided for @playbackStopped.
  ///
  /// In en, this message translates to:
  /// **'Playback stopped. Check your connection, then try again from where you were.'**
  String get playbackStopped;

  /// No description provided for @episodeHeading.
  ///
  /// In en, this message translates to:
  /// **'{title} · S{season} E{episode}'**
  String episodeHeading(String title, int season, int episode);

  /// No description provided for @nextEpisode.
  ///
  /// In en, this message translates to:
  /// **'Next episode'**
  String get nextEpisode;

  /// No description provided for @nextEpisodeOf.
  ///
  /// In en, this message translates to:
  /// **'Next episode: season {season}, episode {episode}'**
  String nextEpisodeOf(int season, int episode);

  /// No description provided for @upNext.
  ///
  /// In en, this message translates to:
  /// **'Up next: S{season} E{episode}'**
  String upNext(int season, int episode);

  /// No description provided for @loadingVideo.
  ///
  /// In en, this message translates to:
  /// **'Loading the video'**
  String get loadingVideo;

  /// No description provided for @pause.
  ///
  /// In en, this message translates to:
  /// **'Pause'**
  String get pause;

  /// No description provided for @play.
  ///
  /// In en, this message translates to:
  /// **'Play'**
  String get play;

  /// No description provided for @position.
  ///
  /// In en, this message translates to:
  /// **'Position'**
  String get position;

  /// No description provided for @signInToWatch.
  ///
  /// In en, this message translates to:
  /// **'Sign in to watch.'**
  String get signInToWatch;

  /// No description provided for @notReadyToWatch.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be watched yet.'**
  String get notReadyToWatch;

  /// No description provided for @adminOnly.
  ///
  /// In en, this message translates to:
  /// **'This account isn\'t an admin.'**
  String get adminOnly;

  /// No description provided for @searchHeading.
  ///
  /// In en, this message translates to:
  /// **'Search'**
  String get searchHeading;

  /// No description provided for @searchIdleTitle.
  ///
  /// In en, this message translates to:
  /// **'Find a movie, series or VJ'**
  String get searchIdleTitle;

  /// No description provided for @searchIdleMessage.
  ///
  /// In en, this message translates to:
  /// **'Type at least {count} letters of a title or a VJ\'s name.'**
  String searchIdleMessage(int count);

  /// No description provided for @searchFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t search'**
  String get searchFailed;

  /// No description provided for @searchNoneTitle.
  ///
  /// In en, this message translates to:
  /// **'Nothing matches'**
  String get searchNoneTitle;

  /// No description provided for @searchNoneMessage.
  ///
  /// In en, this message translates to:
  /// **'No title or VJ in VeloraUG matches \"{query}\".'**
  String searchNoneMessage(String query);

  /// No description provided for @searchResultCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 result for \"{query}\"} other{{count} results for \"{query}\"}}'**
  String searchResultCount(int count, String query);

  /// No description provided for @searchResultsFor.
  ///
  /// In en, this message translates to:
  /// **'Results for \"{query}\"'**
  String searchResultsFor(String query);

  /// No description provided for @searchDescribeLabel.
  ///
  /// In en, this message translates to:
  /// **'Search movies, series and VJs'**
  String get searchDescribeLabel;

  /// Shown only while the server says search understands descriptions (AI search).
  ///
  /// In en, this message translates to:
  /// **'Search movies, series, VJs or describe what you want to watch…'**
  String get searchDescribeHint;

  /// No description provided for @searchDescribeIdleTitle.
  ///
  /// In en, this message translates to:
  /// **'Find something to watch'**
  String get searchDescribeIdleTitle;

  /// No description provided for @searchDescribeIdleMessage.
  ///
  /// In en, this message translates to:
  /// **'Type a title, a VJ\'s name, or a few words about what you\'d like to watch.'**
  String get searchDescribeIdleMessage;

  /// No description provided for @searchExamplesLabel.
  ///
  /// In en, this message translates to:
  /// **'Try'**
  String get searchExamplesLabel;

  /// No description provided for @searchExampleFunny.
  ///
  /// In en, this message translates to:
  /// **'a funny family movie'**
  String get searchExampleFunny;

  /// No description provided for @searchExampleAction.
  ///
  /// In en, this message translates to:
  /// **'action with car chases'**
  String get searchExampleAction;

  /// No description provided for @searchExampleLove.
  ///
  /// In en, this message translates to:
  /// **'a love story'**
  String get searchExampleLove;

  /// No description provided for @searchDescribeNoneMessage.
  ///
  /// In en, this message translates to:
  /// **'Nothing in VeloraUG matches \"{query}\". Try a title, a VJ\'s name, or other words for the story.'**
  String searchDescribeNoneMessage(String query);

  /// No description provided for @signedOutTitle.
  ///
  /// In en, this message translates to:
  /// **'You\'re signed out'**
  String get signedOutTitle;

  /// No description provided for @signedInTitle.
  ///
  /// In en, this message translates to:
  /// **'You\'re signed in'**
  String get signedInTitle;

  /// No description provided for @signInNotSetUp.
  ///
  /// In en, this message translates to:
  /// **'Sign-in isn\'t set up in this version of the app.'**
  String get signInNotSetUp;

  /// No description provided for @checkingSignIn.
  ///
  /// In en, this message translates to:
  /// **'Checking your sign-in'**
  String get checkingSignIn;

  /// No description provided for @takesAMoment.
  ///
  /// In en, this message translates to:
  /// **'This takes a moment.'**
  String get takesAMoment;

  /// No description provided for @signInExplained.
  ///
  /// In en, this message translates to:
  /// **'Sign in, or create an account, on the VeloraUG sign-in page. It opens in your browser.'**
  String get signInExplained;

  /// No description provided for @signIn.
  ///
  /// In en, this message translates to:
  /// **'Sign in'**
  String get signIn;

  /// No description provided for @signOut.
  ///
  /// In en, this message translates to:
  /// **'Sign out'**
  String get signOut;

  /// No description provided for @waitingForSignIn.
  ///
  /// In en, this message translates to:
  /// **'Waiting for the sign-in page…'**
  String get waitingForSignIn;

  /// No description provided for @signingOut.
  ///
  /// In en, this message translates to:
  /// **'Signing out…'**
  String get signingOut;

  /// No description provided for @signedInOnDevice.
  ///
  /// In en, this message translates to:
  /// **'Your account is signed in on this device.'**
  String get signedInOnDevice;

  /// No description provided for @signInCancelled.
  ///
  /// In en, this message translates to:
  /// **'Sign-in was cancelled, so you\'re still signed out.'**
  String get signInCancelled;

  /// No description provided for @signInBrowserFailed.
  ///
  /// In en, this message translates to:
  /// **'The sign-in page couldn\'t open. Check that a browser is available, and on the web that pop-ups are allowed, then try again.'**
  String get signInBrowserFailed;

  /// No description provided for @signInDenied.
  ///
  /// In en, this message translates to:
  /// **'You didn\'t allow VeloraUG to use your account, so you\'re still signed out.'**
  String get signInDenied;

  /// No description provided for @signInTimedOut.
  ///
  /// In en, this message translates to:
  /// **'The sign-in timed out. Press Sign in to start again.'**
  String get signInTimedOut;

  /// No description provided for @signInNetwork.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG couldn\'t reach the sign-in service. Check your connection and try again.'**
  String get signInNetwork;

  /// No description provided for @signInUnverified.
  ///
  /// In en, this message translates to:
  /// **'The sign-in couldn\'t be verified, so it was stopped. Please try again.'**
  String get signInUnverified;

  /// No description provided for @signInTryAgain.
  ///
  /// In en, this message translates to:
  /// **'The sign-in didn\'t finish. Please try again.'**
  String get signInTryAgain;

  /// No description provided for @sessionEnded.
  ///
  /// In en, this message translates to:
  /// **'Your sign-in has ended. Sign in again to continue.'**
  String get sessionEnded;

  /// No description provided for @signedOutNotice.
  ///
  /// In en, this message translates to:
  /// **'You\'re signed out.'**
  String get signedOutNotice;

  /// No description provided for @signedOutOffline.
  ///
  /// In en, this message translates to:
  /// **'You\'re signed out on this device. VeloraUG couldn\'t reach the sign-in service, so the browser may still remember you. On a shared device, sign in and out again when you are online.'**
  String get signedOutOffline;

  /// No description provided for @signedOutBrowserKept.
  ///
  /// In en, this message translates to:
  /// **'You\'re signed out on this device, but the browser sign-out didn\'t finish, so the browser may still remember you. On a shared device, sign in and out again.'**
  String get signedOutBrowserKept;

  /// No description provided for @yourProfile.
  ///
  /// In en, this message translates to:
  /// **'Your profile'**
  String get yourProfile;

  /// No description provided for @loadingProfile.
  ///
  /// In en, this message translates to:
  /// **'Loading your profile…'**
  String get loadingProfile;

  /// No description provided for @noDisplayName.
  ///
  /// In en, this message translates to:
  /// **'You haven\'t set a display name yet.'**
  String get noDisplayName;

  /// No description provided for @displayNameIs.
  ///
  /// In en, this message translates to:
  /// **'Your display name is {name}.'**
  String displayNameIs(String name);

  /// No description provided for @displayName.
  ///
  /// In en, this message translates to:
  /// **'Display name'**
  String get displayName;

  /// No description provided for @displayNameHelp.
  ///
  /// In en, this message translates to:
  /// **'Up to {max} characters. Leave it empty to remove it.'**
  String displayNameHelp(int max);

  /// No description provided for @nameTooLong.
  ///
  /// In en, this message translates to:
  /// **'Use {max} characters or fewer.'**
  String nameTooLong(int max);

  /// No description provided for @nameRemoved.
  ///
  /// In en, this message translates to:
  /// **'Your name was removed.'**
  String get nameRemoved;

  /// No description provided for @saveName.
  ///
  /// In en, this message translates to:
  /// **'Save name'**
  String get saveName;

  /// No description provided for @profileSignedOut.
  ///
  /// In en, this message translates to:
  /// **'Sign in to see your profile.'**
  String get profileSignedOut;

  /// No description provided for @profileInvalidName.
  ///
  /// In en, this message translates to:
  /// **'Use 1 to 80 characters for your name.'**
  String get profileInvalidName;

  /// No description provided for @adminNotSetUp.
  ///
  /// In en, this message translates to:
  /// **'The admin screens aren\'t set up in this version of the app.'**
  String get adminNotSetUp;

  /// No description provided for @adminSignedOut.
  ///
  /// In en, this message translates to:
  /// **'Sign in as an admin to do this.'**
  String get adminSignedOut;

  /// No description provided for @adminNotFound.
  ///
  /// In en, this message translates to:
  /// **'That no longer exists. Refresh to see the latest.'**
  String get adminNotFound;

  /// No description provided for @adminConflict.
  ///
  /// In en, this message translates to:
  /// **'That can\'t be done right now.'**
  String get adminConflict;

  /// No description provided for @adminInvalid.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG refused that.'**
  String get adminInvalid;

  /// No description provided for @adminBadImage.
  ///
  /// In en, this message translates to:
  /// **'Use a JPEG, PNG or WebP image of at most 2 MB.'**
  String get adminBadImage;

  /// No description provided for @adminLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load this'**
  String get adminLoadFailed;

  /// No description provided for @adminDrafts.
  ///
  /// In en, this message translates to:
  /// **'Drafts'**
  String get adminDrafts;

  /// No description provided for @adminVjs.
  ///
  /// In en, this message translates to:
  /// **'VJs'**
  String get adminVjs;

  /// No description provided for @adminSettings.
  ///
  /// In en, this message translates to:
  /// **'Settings'**
  String get adminSettings;

  /// No description provided for @statusDraft.
  ///
  /// In en, this message translates to:
  /// **'Draft'**
  String get statusDraft;

  /// No description provided for @statusPublished.
  ///
  /// In en, this message translates to:
  /// **'Published'**
  String get statusPublished;

  /// No description provided for @statusHidden.
  ///
  /// In en, this message translates to:
  /// **'Hidden'**
  String get statusHidden;

  /// No description provided for @testFilm.
  ///
  /// In en, this message translates to:
  /// **'Test film'**
  String get testFilm;

  /// No description provided for @noVjYet.
  ///
  /// In en, this message translates to:
  /// **'No VJ yet'**
  String get noVjYet;

  /// No description provided for @needed.
  ///
  /// In en, this message translates to:
  /// **'Needed'**
  String get needed;

  /// No description provided for @adminDraftsIntro.
  ///
  /// In en, this message translates to:
  /// **'Drafts, hidden titles, and series with new episodes waiting. Each says what it still needs.'**
  String get adminDraftsIntro;

  /// No description provided for @newDraft.
  ///
  /// In en, this message translates to:
  /// **'New draft'**
  String get newDraft;

  /// No description provided for @noDraftsTitle.
  ///
  /// In en, this message translates to:
  /// **'No drafts'**
  String get noDraftsTitle;

  /// No description provided for @noDraftsMessage.
  ///
  /// In en, this message translates to:
  /// **'Start a draft for each translated movie or series, then upload its video with the key it gives you.'**
  String get noDraftsMessage;

  /// No description provided for @stillNeeds.
  ///
  /// In en, this message translates to:
  /// **'Still needs: {list}'**
  String stillNeeds(String list);

  /// No description provided for @episodesWaiting.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 episode waiting for approval} other{{count} episodes waiting for approval}}'**
  String episodesWaiting(int count);

  /// No description provided for @readyToPublish.
  ///
  /// In en, this message translates to:
  /// **'Ready to publish.'**
  String get readyToPublish;

  /// No description provided for @newDraftIntro.
  ///
  /// In en, this message translates to:
  /// **'Give the title as the VJ\'s edition is known. Details, poster and VJ credit come after the video is uploaded.'**
  String get newDraftIntro;

  /// No description provided for @titleAsSubmitted.
  ///
  /// In en, this message translates to:
  /// **'Title'**
  String get titleAsSubmitted;

  /// No description provided for @titleAsSubmittedHelp.
  ///
  /// In en, this message translates to:
  /// **'Shown to viewers. TMDB is searched with it.'**
  String get titleAsSubmittedHelp;

  /// No description provided for @language.
  ///
  /// In en, this message translates to:
  /// **'Language'**
  String get language;

  /// No description provided for @yearOptional.
  ///
  /// In en, this message translates to:
  /// **'Year (optional)'**
  String get yearOptional;

  /// No description provided for @season.
  ///
  /// In en, this message translates to:
  /// **'Season'**
  String get season;

  /// No description provided for @episode.
  ///
  /// In en, this message translates to:
  /// **'Episode'**
  String get episode;

  /// No description provided for @episodeTitleOptional.
  ///
  /// In en, this message translates to:
  /// **'Episode title (optional)'**
  String get episodeTitleOptional;

  /// No description provided for @startDraft.
  ///
  /// In en, this message translates to:
  /// **'Start draft'**
  String get startDraft;

  /// No description provided for @uploadKeyTitle.
  ///
  /// In en, this message translates to:
  /// **'Upload key'**
  String get uploadKeyTitle;

  /// No description provided for @uploadKeyOnce.
  ///
  /// In en, this message translates to:
  /// **'Copy this key now. It is shown only once, and VeloraUG doesn\'t keep it.'**
  String get uploadKeyOnce;

  /// No description provided for @uploadKeyExpires.
  ///
  /// In en, this message translates to:
  /// **'It works until {date}, for one upload.'**
  String uploadKeyExpires(String date);

  /// No description provided for @uploadKeyHowTo.
  ///
  /// In en, this message translates to:
  /// **'Upload the video with: python tools/veloraug_upload.py <file>, and paste the key when asked.'**
  String get uploadKeyHowTo;

  /// No description provided for @draft.
  ///
  /// In en, this message translates to:
  /// **'Draft'**
  String get draft;

  /// No description provided for @renameTitle.
  ///
  /// In en, this message translates to:
  /// **'Change the title'**
  String get renameTitle;

  /// No description provided for @displayTitle.
  ///
  /// In en, this message translates to:
  /// **'Title shown to viewers'**
  String get displayTitle;

  /// No description provided for @video.
  ///
  /// In en, this message translates to:
  /// **'Video'**
  String get video;

  /// No description provided for @videosIntro.
  ///
  /// In en, this message translates to:
  /// **'Preview each video before confirming its VJ credit.'**
  String get videosIntro;

  /// No description provided for @addEpisode.
  ///
  /// In en, this message translates to:
  /// **'Add episode'**
  String get addEpisode;

  /// No description provided for @movieVideo.
  ///
  /// In en, this message translates to:
  /// **'The movie'**
  String get movieVideo;

  /// No description provided for @episodeShort.
  ///
  /// In en, this message translates to:
  /// **'S{season} E{episode}'**
  String episodeShort(int season, int episode);

  /// No description provided for @approved.
  ///
  /// In en, this message translates to:
  /// **'Approved'**
  String get approved;

  /// No description provided for @waitingApproval.
  ///
  /// In en, this message translates to:
  /// **'Waiting for approval'**
  String get waitingApproval;

  /// No description provided for @fileName.
  ///
  /// In en, this message translates to:
  /// **'File: {name}'**
  String fileName(String name);

  /// No description provided for @fileTags.
  ///
  /// In en, this message translates to:
  /// **'Tags: {tags}'**
  String fileTags(String tags);

  /// No description provided for @preview.
  ///
  /// In en, this message translates to:
  /// **'Preview'**
  String get preview;

  /// No description provided for @approveEpisode.
  ///
  /// In en, this message translates to:
  /// **'Approve episode'**
  String get approveEpisode;

  /// No description provided for @episodeApproved.
  ///
  /// In en, this message translates to:
  /// **'Episode approved. Viewers can now watch it.'**
  String get episodeApproved;

  /// No description provided for @newUploadKey.
  ///
  /// In en, this message translates to:
  /// **'New upload key'**
  String get newUploadKey;

  /// No description provided for @keyLabel.
  ///
  /// In en, this message translates to:
  /// **'Who it\'s for'**
  String get keyLabel;

  /// No description provided for @keyLabelHelp.
  ///
  /// In en, this message translates to:
  /// **'A name to tell keys apart, such as \"Owner\" or \"Better copy\".'**
  String get keyLabelHelp;

  /// No description provided for @keyLabelDefault.
  ///
  /// In en, this message translates to:
  /// **'Owner'**
  String get keyLabelDefault;

  /// No description provided for @keyLine.
  ///
  /// In en, this message translates to:
  /// **'Key \"{label}\", unused, until {date}'**
  String keyLine(String label, String date);

  /// No description provided for @revoke.
  ///
  /// In en, this message translates to:
  /// **'Revoke'**
  String get revoke;

  /// No description provided for @revokeKeyTitle.
  ///
  /// In en, this message translates to:
  /// **'Revoke this key?'**
  String get revokeKeyTitle;

  /// No description provided for @revokeKeyMessage.
  ///
  /// In en, this message translates to:
  /// **'The key \"{label}\" will stop working at once.'**
  String revokeKeyMessage(String label);

  /// No description provided for @keyRevoked.
  ///
  /// In en, this message translates to:
  /// **'Key revoked.'**
  String get keyRevoked;

  /// No description provided for @videoNone.
  ///
  /// In en, this message translates to:
  /// **'Not uploaded'**
  String get videoNone;

  /// No description provided for @videoUploading.
  ///
  /// In en, this message translates to:
  /// **'Uploading'**
  String get videoUploading;

  /// No description provided for @videoChecking.
  ///
  /// In en, this message translates to:
  /// **'Checking'**
  String get videoChecking;

  /// No description provided for @videoConverting.
  ///
  /// In en, this message translates to:
  /// **'Converting'**
  String get videoConverting;

  /// No description provided for @videoReady.
  ///
  /// In en, this message translates to:
  /// **'Ready'**
  String get videoReady;

  /// No description provided for @videoRefused.
  ///
  /// In en, this message translates to:
  /// **'Refused'**
  String get videoRefused;

  /// No description provided for @videoFailed.
  ///
  /// In en, this message translates to:
  /// **'Failed'**
  String get videoFailed;

  /// No description provided for @videoRemoved.
  ///
  /// In en, this message translates to:
  /// **'Removed'**
  String get videoRemoved;

  /// No description provided for @details.
  ///
  /// In en, this message translates to:
  /// **'Details'**
  String get details;

  /// No description provided for @lookupWaiting.
  ///
  /// In en, this message translates to:
  /// **'TMDB is searched once the video is ready.'**
  String get lookupWaiting;

  /// No description provided for @lookupClear.
  ///
  /// In en, this message translates to:
  /// **'TMDB found a clear match, filled in below.'**
  String get lookupClear;

  /// No description provided for @lookupChoose.
  ///
  /// In en, this message translates to:
  /// **'TMDB found several possible titles. Choose the right one.'**
  String get lookupChoose;

  /// No description provided for @lookupNone.
  ///
  /// In en, this message translates to:
  /// **'TMDB found nothing. Search again with another title, give a TMDB ID, or type the details in.'**
  String get lookupNone;

  /// No description provided for @lookupFailed.
  ///
  /// In en, this message translates to:
  /// **'TMDB couldn\'t be reached. Search again, or type the details in.'**
  String get lookupFailed;

  /// No description provided for @lookupChosen.
  ///
  /// In en, this message translates to:
  /// **'Details chosen from TMDB.'**
  String get lookupChosen;

  /// No description provided for @lookupManual.
  ///
  /// In en, this message translates to:
  /// **'Details typed in.'**
  String get lookupManual;

  /// No description provided for @tmdbId.
  ///
  /// In en, this message translates to:
  /// **'TMDB {id}'**
  String tmdbId(int id);

  /// No description provided for @useThis.
  ///
  /// In en, this message translates to:
  /// **'Use this'**
  String get useThis;

  /// No description provided for @searchTmdbAgain.
  ///
  /// In en, this message translates to:
  /// **'Search TMDB again'**
  String get searchTmdbAgain;

  /// No description provided for @titleToSearch.
  ///
  /// In en, this message translates to:
  /// **'Title to search'**
  String get titleToSearch;

  /// No description provided for @titleToSearchHelp.
  ///
  /// In en, this message translates to:
  /// **'Without the VJ\'s name or words like \"translated\".'**
  String get titleToSearchHelp;

  /// No description provided for @useTmdbId.
  ///
  /// In en, this message translates to:
  /// **'Use a TMDB ID'**
  String get useTmdbId;

  /// No description provided for @tmdbIdLabel.
  ///
  /// In en, this message translates to:
  /// **'TMDB ID'**
  String get tmdbIdLabel;

  /// No description provided for @tmdbIdHelpMovie.
  ///
  /// In en, this message translates to:
  /// **'The number in the movie\'s address on themoviedb.org.'**
  String get tmdbIdHelpMovie;

  /// No description provided for @tmdbIdHelpSeries.
  ///
  /// In en, this message translates to:
  /// **'The number in the series\' address on themoviedb.org.'**
  String get tmdbIdHelpSeries;

  /// No description provided for @typeDetails.
  ///
  /// In en, this message translates to:
  /// **'Type the details in'**
  String get typeDetails;

  /// No description provided for @originalTitle.
  ///
  /// In en, this message translates to:
  /// **'Original title'**
  String get originalTitle;

  /// No description provided for @runtimeOptional.
  ///
  /// In en, this message translates to:
  /// **'Length in minutes (optional)'**
  String get runtimeOptional;

  /// No description provided for @genresOptional.
  ///
  /// In en, this message translates to:
  /// **'Genres (optional)'**
  String get genresOptional;

  /// No description provided for @genresHelp.
  ///
  /// In en, this message translates to:
  /// **'Separated by commas, such as: Action, Drama'**
  String get genresHelp;

  /// No description provided for @overviewOptional.
  ///
  /// In en, this message translates to:
  /// **'Description (optional)'**
  String get overviewOptional;

  /// No description provided for @poster.
  ///
  /// In en, this message translates to:
  /// **'Poster'**
  String get poster;

  /// No description provided for @showTmdbPosters.
  ///
  /// In en, this message translates to:
  /// **'Show TMDB\'s posters'**
  String get showTmdbPosters;

  /// No description provided for @uploadPoster.
  ///
  /// In en, this message translates to:
  /// **'Upload a poster'**
  String get uploadPoster;

  /// No description provided for @noTmdbPosters.
  ///
  /// In en, this message translates to:
  /// **'TMDB has no English posters for this title. Upload one instead.'**
  String get noTmdbPosters;

  /// No description provided for @choosePoster.
  ///
  /// In en, this message translates to:
  /// **'Use this poster'**
  String get choosePoster;

  /// No description provided for @posterUploaded.
  ///
  /// In en, this message translates to:
  /// **'Poster uploaded and chosen.'**
  String get posterUploaded;

  /// No description provided for @imageTooBig.
  ///
  /// In en, this message translates to:
  /// **'That image is over 2 MB. Use a smaller one.'**
  String get imageTooBig;

  /// No description provided for @vjCredit.
  ///
  /// In en, this message translates to:
  /// **'VJ credit'**
  String get vjCredit;

  /// No description provided for @creditIntro.
  ///
  /// In en, this message translates to:
  /// **'Nothing is credited until you confirm it. Preview the video first: a wrong credit is a real harm to a VJ.'**
  String get creditIntro;

  /// No description provided for @creditedTo.
  ///
  /// In en, this message translates to:
  /// **'Credited to {name}.'**
  String creditedTo(String name);

  /// No description provided for @suggestions.
  ///
  /// In en, this message translates to:
  /// **'Suggested from the file'**
  String get suggestions;

  /// No description provided for @noSuggestions.
  ///
  /// In en, this message translates to:
  /// **'The file names no known VJ. Choose one, or add a new VJ.'**
  String get noSuggestions;

  /// No description provided for @suggestionLine.
  ///
  /// In en, this message translates to:
  /// **'{name}, found in {foundIn}'**
  String suggestionLine(String name, String foundIn);

  /// No description provided for @creditThisVj.
  ///
  /// In en, this message translates to:
  /// **'Credit this VJ'**
  String get creditThisVj;

  /// No description provided for @addAndCredit.
  ///
  /// In en, this message translates to:
  /// **'Add {name} and credit them'**
  String addAndCredit(String name);

  /// No description provided for @chooseVj.
  ///
  /// In en, this message translates to:
  /// **'Choose a VJ'**
  String get chooseVj;

  /// No description provided for @addNewVj.
  ///
  /// In en, this message translates to:
  /// **'Add a new VJ'**
  String get addNewVj;

  /// No description provided for @vjName.
  ///
  /// In en, this message translates to:
  /// **'VJ\'s name'**
  String get vjName;

  /// No description provided for @confirmCreditTitle.
  ///
  /// In en, this message translates to:
  /// **'Confirm the VJ credit'**
  String get confirmCreditTitle;

  /// No description provided for @confirmCreditMessage.
  ///
  /// In en, this message translates to:
  /// **'Credit {name} for \"{title}\"? Confirm only after previewing the video.'**
  String confirmCreditMessage(String name, String title);

  /// No description provided for @confirmCredit.
  ///
  /// In en, this message translates to:
  /// **'Confirm credit'**
  String get confirmCredit;

  /// No description provided for @missingVideo.
  ///
  /// In en, this message translates to:
  /// **'a ready video'**
  String get missingVideo;

  /// No description provided for @missingDetails.
  ///
  /// In en, this message translates to:
  /// **'details, from TMDB or typed in'**
  String get missingDetails;

  /// No description provided for @missingPoster.
  ///
  /// In en, this message translates to:
  /// **'a chosen poster'**
  String get missingPoster;

  /// No description provided for @missingCredit.
  ///
  /// In en, this message translates to:
  /// **'a confirmed VJ credit'**
  String get missingCredit;

  /// No description provided for @publishing.
  ///
  /// In en, this message translates to:
  /// **'Publishing'**
  String get publishing;

  /// No description provided for @cantPublishYet.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be published yet. It still needs:'**
  String get cantPublishYet;

  /// No description provided for @publishedExplained.
  ///
  /// In en, this message translates to:
  /// **'Viewers can see this. New episodes wait for your approval.'**
  String get publishedExplained;

  /// No description provided for @publish.
  ///
  /// In en, this message translates to:
  /// **'Publish'**
  String get publish;

  /// No description provided for @publishedNow.
  ///
  /// In en, this message translates to:
  /// **'Published. Viewers can now see it.'**
  String get publishedNow;

  /// No description provided for @hide.
  ///
  /// In en, this message translates to:
  /// **'Hide'**
  String get hide;

  /// No description provided for @hideTitle.
  ///
  /// In en, this message translates to:
  /// **'Hide this title?'**
  String get hideTitle;

  /// No description provided for @hideMessage.
  ///
  /// In en, this message translates to:
  /// **'Viewers won\'t see it, and anyone watching it is stopped. You can publish it again later.'**
  String get hideMessage;

  /// No description provided for @hiddenNow.
  ///
  /// In en, this message translates to:
  /// **'Hidden from viewers.'**
  String get hiddenNow;

  /// No description provided for @adminVjsIntro.
  ///
  /// In en, this message translates to:
  /// **'Every VJ, published or not. Other spellings help suggest the credit from a file\'s name.'**
  String get adminVjsIntro;

  /// No description provided for @addVj.
  ///
  /// In en, this message translates to:
  /// **'Add a VJ'**
  String get addVj;

  /// No description provided for @editVj.
  ///
  /// In en, this message translates to:
  /// **'Change this VJ'**
  String get editVj;

  /// No description provided for @noVjsTitle.
  ///
  /// In en, this message translates to:
  /// **'No VJs yet'**
  String get noVjsTitle;

  /// No description provided for @noVjsMessage.
  ///
  /// In en, this message translates to:
  /// **'Add a VJ here, or while confirming a credit.'**
  String get noVjsMessage;

  /// No description provided for @publishedCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{Nothing published} =1{1 published} other{{count} published}}'**
  String publishedCount(int count);

  /// No description provided for @alsoSpelled.
  ///
  /// In en, this message translates to:
  /// **'Also: {names}'**
  String alsoSpelled(String names);

  /// No description provided for @uploadPhoto.
  ///
  /// In en, this message translates to:
  /// **'Upload a photo'**
  String get uploadPhoto;

  /// No description provided for @photoUploaded.
  ///
  /// In en, this message translates to:
  /// **'Photo uploaded.'**
  String get photoUploaded;

  /// No description provided for @photoAfterAdding.
  ///
  /// In en, this message translates to:
  /// **'Add the VJ first, then their photo.'**
  String get photoAfterAdding;

  /// No description provided for @vjNameHelp.
  ///
  /// In en, this message translates to:
  /// **'As viewers know them, such as \"VJ Junior\". Shown on posters.'**
  String get vjNameHelp;

  /// No description provided for @otherSpellings.
  ///
  /// In en, this message translates to:
  /// **'Other spellings (optional)'**
  String get otherSpellings;

  /// No description provided for @otherSpellingsHelp.
  ///
  /// In en, this message translates to:
  /// **'Separated by commas, as they appear in file names.'**
  String get otherSpellingsHelp;

  /// No description provided for @bio.
  ///
  /// In en, this message translates to:
  /// **'Biography (optional)'**
  String get bio;

  /// No description provided for @admins.
  ///
  /// In en, this message translates to:
  /// **'Admins'**
  String get admins;

  /// No description provided for @adminsIntro.
  ///
  /// In en, this message translates to:
  /// **'Admins can publish titles and add or remove other admins. The last admin can\'t be removed.'**
  String get adminsIntro;

  /// No description provided for @addedOn.
  ///
  /// In en, this message translates to:
  /// **'Added on {date}'**
  String addedOn(String date);

  /// No description provided for @addedByOn.
  ///
  /// In en, this message translates to:
  /// **'Added by {email} on {date}'**
  String addedByOn(String email, String date);

  /// No description provided for @lastAdmin.
  ///
  /// In en, this message translates to:
  /// **'Last admin'**
  String get lastAdmin;

  /// No description provided for @adminEmail.
  ///
  /// In en, this message translates to:
  /// **'Email of the new admin'**
  String get adminEmail;

  /// No description provided for @adminEmailHelp.
  ///
  /// In en, this message translates to:
  /// **'They must have signed in to VeloraUG once, and confirmed this email.'**
  String get adminEmailHelp;

  /// No description provided for @enterEmail.
  ///
  /// In en, this message translates to:
  /// **'Enter an email address.'**
  String get enterEmail;

  /// No description provided for @addAdmin.
  ///
  /// In en, this message translates to:
  /// **'Add admin'**
  String get addAdmin;

  /// No description provided for @adminAdded.
  ///
  /// In en, this message translates to:
  /// **'{email} is now an admin.'**
  String adminAdded(String email);

  /// No description provided for @adminRemoved.
  ///
  /// In en, this message translates to:
  /// **'{who} is no longer an admin.'**
  String adminRemoved(String who);

  /// No description provided for @removeAdminTitle.
  ///
  /// In en, this message translates to:
  /// **'Remove this admin?'**
  String get removeAdminTitle;

  /// No description provided for @removeAdminMessage.
  ///
  /// In en, this message translates to:
  /// **'{who} will no longer see the admin screens.'**
  String removeAdminMessage(String who);

  /// No description provided for @languages.
  ///
  /// In en, this message translates to:
  /// **'Languages'**
  String get languages;

  /// No description provided for @languagesIntro.
  ///
  /// In en, this message translates to:
  /// **'Editions can be in any of these. Browsing by language appears once a second language has something published.'**
  String get languagesIntro;

  /// No description provided for @languageCode.
  ///
  /// In en, this message translates to:
  /// **'Language code'**
  String get languageCode;

  /// No description provided for @languageCodeHelp.
  ///
  /// In en, this message translates to:
  /// **'Two or three letters, such as \"nyn\" for Runyankole.'**
  String get languageCodeHelp;

  /// No description provided for @languageCodeInvalid.
  ///
  /// In en, this message translates to:
  /// **'Use two or three letters.'**
  String get languageCodeInvalid;

  /// No description provided for @languageName.
  ///
  /// In en, this message translates to:
  /// **'Language name'**
  String get languageName;

  /// No description provided for @addLanguage.
  ///
  /// In en, this message translates to:
  /// **'Add language'**
  String get addLanguage;

  /// No description provided for @languageAdded.
  ///
  /// In en, this message translates to:
  /// **'{name} added.'**
  String languageAdded(String name);

  /// No description provided for @adminUploads.
  ///
  /// In en, this message translates to:
  /// **'Uploads'**
  String get adminUploads;

  /// No description provided for @adminUploadsIntro.
  ///
  /// In en, this message translates to:
  /// **'Upload videos from this browser. Each file becomes a draft, or an episode of a series, and carries on after a lost connection, a closed tab or a power cut.'**
  String get adminUploadsIntro;

  /// No description provided for @uploadsNotSetUpTitle.
  ///
  /// In en, this message translates to:
  /// **'Uploading isn\'t set up'**
  String get uploadsNotSetUpTitle;

  /// No description provided for @uploadsNotSetUpMessage.
  ///
  /// In en, this message translates to:
  /// **'This build has no upload address. Upload with tools/veloraug_upload.py instead, or set UPLOAD_BASE_URL.'**
  String get uploadsNotSetUpMessage;

  /// No description provided for @dropVideosHere.
  ///
  /// In en, this message translates to:
  /// **'Drag video files here'**
  String get dropVideosHere;

  /// No description provided for @dropToAdd.
  ///
  /// In en, this message translates to:
  /// **'Drop to add them'**
  String get dropToAdd;

  /// No description provided for @chooseFiles.
  ///
  /// In en, this message translates to:
  /// **'Choose files'**
  String get chooseFiles;

  /// No description provided for @chooseFile.
  ///
  /// In en, this message translates to:
  /// **'Choose the file'**
  String get chooseFile;

  /// No description provided for @uploadsHowItWorks.
  ///
  /// In en, this message translates to:
  /// **'Two upload at a time. If the connection drops, they carry on by themselves. If this page closes, open Uploads again to carry on from where they stopped.'**
  String get uploadsHowItWorks;

  /// No description provided for @namingGuideTitle.
  ///
  /// In en, this message translates to:
  /// **'How to name files'**
  String get namingGuideTitle;

  /// No description provided for @namingGuideIntro.
  ///
  /// In en, this message translates to:
  /// **'Name each file with the VJ first, so files sort and search by VJ, and the upload screen fills everything in:'**
  String get namingGuideIntro;

  /// No description provided for @namingGuideMovie.
  ///
  /// In en, this message translates to:
  /// **'VJ Junior - Commando (1985).mp4'**
  String get namingGuideMovie;

  /// No description provided for @namingGuideEpisode.
  ///
  /// In en, this message translates to:
  /// **'VJ Junior - Prison Break S01E02.mp4'**
  String get namingGuideEpisode;

  /// No description provided for @namingGuideRules.
  ///
  /// In en, this message translates to:
  /// **'\"VJ\" and the VJ\'s name, then \" - \", then the title. A movie\'s year in brackets. An episode\'s season and number as S01E02. Words like HD, 720p and Luganda are ignored.'**
  String get namingGuideRules;

  /// No description provided for @reviewUploadsTitle.
  ///
  /// In en, this message translates to:
  /// **'Check {count, plural, =1{1 file} other{{count} files}} before uploading'**
  String reviewUploadsTitle(int count);

  /// No description provided for @reviewUploadsIntro.
  ///
  /// In en, this message translates to:
  /// **'Each row was filled in from the file\'s name. Change anything that\'s wrong. Choosing a VJ here, then starting, confirms their credit.'**
  String get reviewUploadsIntro;

  /// No description provided for @kind.
  ///
  /// In en, this message translates to:
  /// **'Movie or series'**
  String get kind;

  /// No description provided for @addToSeries.
  ///
  /// In en, this message translates to:
  /// **'Series'**
  String get addToSeries;

  /// No description provided for @newSeries.
  ///
  /// In en, this message translates to:
  /// **'A new series'**
  String get newSeries;

  /// No description provided for @leaveOut.
  ///
  /// In en, this message translates to:
  /// **'Leave this file out'**
  String get leaveOut;

  /// No description provided for @episodeGoesTo.
  ///
  /// In en, this message translates to:
  /// **'Added to {title}, by {vj}.'**
  String episodeGoesTo(String title, String vj);

  /// No description provided for @reviewUnknownVj.
  ///
  /// In en, this message translates to:
  /// **'The file names {vj}, who isn\'t a VJ here yet. Add them on the draft\'s page once it uploads, or choose a VJ.'**
  String reviewUnknownVj(String vj);

  /// No description provided for @reviewVjCredited.
  ///
  /// In en, this message translates to:
  /// **'This VJ is credited when the draft is made.'**
  String get reviewVjCredited;

  /// No description provided for @reviewNeedsTitle.
  ///
  /// In en, this message translates to:
  /// **'Give it a title.'**
  String get reviewNeedsTitle;

  /// No description provided for @reviewBadYear.
  ///
  /// In en, this message translates to:
  /// **'The year must be between 1900 and 2100.'**
  String get reviewBadYear;

  /// No description provided for @reviewNeedsEpisode.
  ///
  /// In en, this message translates to:
  /// **'Give the season and episode numbers.'**
  String get reviewNeedsEpisode;

  /// No description provided for @reviewEpisodeExists.
  ///
  /// In en, this message translates to:
  /// **'This series already has season {season}, episode {episode}.'**
  String reviewEpisodeExists(int season, int episode);

  /// No description provided for @reviewEpisodeTwice.
  ///
  /// In en, this message translates to:
  /// **'Season {season}, episode {episode} is in this list twice.'**
  String reviewEpisodeTwice(int season, int episode);

  /// No description provided for @startUploads.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Start the upload} other{Start {count} uploads}}'**
  String startUploads(int count);

  /// No description provided for @uploadsListTitle.
  ///
  /// In en, this message translates to:
  /// **'Uploads'**
  String get uploadsListTitle;

  /// No description provided for @allVjs.
  ///
  /// In en, this message translates to:
  /// **'All VJs'**
  String get allVjs;

  /// No description provided for @clearFinished.
  ///
  /// In en, this message translates to:
  /// **'Clear finished'**
  String get clearFinished;

  /// No description provided for @uploadsResumedFromDrop.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Carrying on with 1 unfinished upload.} other{Carrying on with {count} unfinished uploads.}}'**
  String uploadsResumedFromDrop(int count);

  /// No description provided for @uploadsNotVideos.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 file isn\'t a video, and was left out.} other{{count} files aren\'t videos, and were left out.}}'**
  String uploadsNotVideos(int count);

  /// No description provided for @uploadNeedsFile.
  ///
  /// In en, this message translates to:
  /// **'Needs its file'**
  String get uploadNeedsFile;

  /// No description provided for @uploadQueued.
  ///
  /// In en, this message translates to:
  /// **'Waiting'**
  String get uploadQueued;

  /// No description provided for @uploadStarting.
  ///
  /// In en, this message translates to:
  /// **'Starting'**
  String get uploadStarting;

  /// No description provided for @uploadUploading.
  ///
  /// In en, this message translates to:
  /// **'Uploading'**
  String get uploadUploading;

  /// No description provided for @uploadPaused.
  ///
  /// In en, this message translates to:
  /// **'Paused'**
  String get uploadPaused;

  /// No description provided for @uploadRetrying.
  ///
  /// In en, this message translates to:
  /// **'Connection lost'**
  String get uploadRetrying;

  /// No description provided for @uploadOffline.
  ///
  /// In en, this message translates to:
  /// **'Offline'**
  String get uploadOffline;

  /// No description provided for @uploadFinished.
  ///
  /// In en, this message translates to:
  /// **'Uploaded'**
  String get uploadFinished;

  /// No description provided for @uploadFailed.
  ///
  /// In en, this message translates to:
  /// **'Stopped'**
  String get uploadFailed;

  /// No description provided for @uploadRemoving.
  ///
  /// In en, this message translates to:
  /// **'Removing'**
  String get uploadRemoving;

  /// No description provided for @uploadPercent.
  ///
  /// In en, this message translates to:
  /// **'{percent}%'**
  String uploadPercent(int percent);

  /// No description provided for @uploadBytesOf.
  ///
  /// In en, this message translates to:
  /// **'{sent} of {size}'**
  String uploadBytesOf(String sent, String size);

  /// No description provided for @uploadSpeed.
  ///
  /// In en, this message translates to:
  /// **'{speed}/s'**
  String uploadSpeed(String speed);

  /// No description provided for @uploadHoursLeft.
  ///
  /// In en, this message translates to:
  /// **'{hours} h {minutes} min left'**
  String uploadHoursLeft(int hours, int minutes);

  /// No description provided for @uploadMinutesLeft.
  ///
  /// In en, this message translates to:
  /// **'{minutes} min left'**
  String uploadMinutesLeft(int minutes);

  /// No description provided for @uploadSecondsLeft.
  ///
  /// In en, this message translates to:
  /// **'{seconds} s left'**
  String uploadSecondsLeft(int seconds);

  /// No description provided for @uploadNeedsFileResume.
  ///
  /// In en, this message translates to:
  /// **'Stopped at {percent}% when the page closed. Press Resume to carry on from there.'**
  String uploadNeedsFileResume(int percent);

  /// No description provided for @uploadNeedsFileDrop.
  ///
  /// In en, this message translates to:
  /// **'Stopped at {percent}% when the page closed. Drop or choose {file} again to carry on from there.'**
  String uploadNeedsFileDrop(int percent, String file);

  /// No description provided for @uploadWaitingTurn.
  ///
  /// In en, this message translates to:
  /// **'Waiting its turn.'**
  String get uploadWaitingTurn;

  /// No description provided for @uploadPreparing.
  ///
  /// In en, this message translates to:
  /// **'Making the draft and starting the upload.'**
  String get uploadPreparing;

  /// No description provided for @uploadPausedAt.
  ///
  /// In en, this message translates to:
  /// **'Paused at {percent}%. Nothing is lost.'**
  String uploadPausedAt(int percent);

  /// No description provided for @uploadRetryIn.
  ///
  /// In en, this message translates to:
  /// **'Stopped at {percent}%. Trying again in {seconds} s.'**
  String uploadRetryIn(int percent, int seconds);

  /// No description provided for @uploadWaitingNetwork.
  ///
  /// In en, this message translates to:
  /// **'Stopped at {percent}%. Carries on when the network is back.'**
  String uploadWaitingNetwork(int percent);

  /// No description provided for @uploadDone.
  ///
  /// In en, this message translates to:
  /// **'Uploaded. It is checked and converted next: see its draft.'**
  String get uploadDone;

  /// No description provided for @uploadRemovingPart.
  ///
  /// In en, this message translates to:
  /// **'Stopping, and deleting the part uploaded.'**
  String get uploadRemovingPart;

  /// No description provided for @uploadKeyRefused.
  ///
  /// In en, this message translates to:
  /// **'The server refused the upload key twice. Try again for a new one.'**
  String get uploadKeyRefused;

  /// No description provided for @uploadTooLarge.
  ///
  /// In en, this message translates to:
  /// **'The file is larger than 50 GB, VeloraUG\'s limit.'**
  String get uploadTooLarge;

  /// No description provided for @uploadRemoveFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t reach the server to delete the part uploaded. Remove it again.'**
  String get uploadRemoveFailed;

  /// No description provided for @uploadUnexpected.
  ///
  /// In en, this message translates to:
  /// **'The upload stopped unexpectedly. Try again.'**
  String get uploadUnexpected;

  /// No description provided for @uploadFileChanged.
  ///
  /// In en, this message translates to:
  /// **'That isn\'t the same file: its size or date has changed. Choose the file that was uploading.'**
  String get uploadFileChanged;

  /// No description provided for @uploadFileUnreadable.
  ///
  /// In en, this message translates to:
  /// **'The browser didn\'t give access to the file. Press Resume and allow it, or drop the file again.'**
  String get uploadFileUnreadable;

  /// No description provided for @uploadRestarted.
  ///
  /// In en, this message translates to:
  /// **'The server had lost this upload, so it started again from the beginning.'**
  String get uploadRestarted;

  /// No description provided for @uploadCreditFailed.
  ///
  /// In en, this message translates to:
  /// **'The VJ wasn\'t credited: {reason} Credit them on the draft\'s page.'**
  String uploadCreditFailed(String reason);

  /// No description provided for @uploadProgressLabel.
  ///
  /// In en, this message translates to:
  /// **'Upload of {file}'**
  String uploadProgressLabel(String file);

  /// No description provided for @resume.
  ///
  /// In en, this message translates to:
  /// **'Resume'**
  String get resume;

  /// No description provided for @tryNow.
  ///
  /// In en, this message translates to:
  /// **'Try now'**
  String get tryNow;

  /// No description provided for @removeAgain.
  ///
  /// In en, this message translates to:
  /// **'Remove again'**
  String get removeAgain;

  /// No description provided for @openDraft.
  ///
  /// In en, this message translates to:
  /// **'Open draft'**
  String get openDraft;

  /// No description provided for @removeUploadTitle.
  ///
  /// In en, this message translates to:
  /// **'Remove this upload?'**
  String get removeUploadTitle;

  /// No description provided for @removeUploadMessage.
  ///
  /// In en, this message translates to:
  /// **'It stops, and the part uploaded is deleted from the server. Its draft stays in Drafts.'**
  String get removeUploadMessage;

  /// No description provided for @quality.
  ///
  /// In en, this message translates to:
  /// **'Quality'**
  String get quality;

  /// No description provided for @qualityAuto.
  ///
  /// In en, this message translates to:
  /// **'Auto'**
  String get qualityAuto;

  /// No description provided for @qualityAutoHelp.
  ///
  /// In en, this message translates to:
  /// **'Changes with your connection'**
  String get qualityAutoHelp;

  /// No description provided for @qualityHd.
  ///
  /// In en, this message translates to:
  /// **'HD'**
  String get qualityHd;

  /// No description provided for @qualityNow.
  ///
  /// In en, this message translates to:
  /// **'Quality: {quality}'**
  String qualityNow(String quality);

  /// No description provided for @yourPass.
  ///
  /// In en, this message translates to:
  /// **'Your pass'**
  String get yourPass;

  /// No description provided for @passActiveUntil.
  ///
  /// In en, this message translates to:
  /// **'Your pass runs until {date}.'**
  String passActiveUntil(String date);

  /// No description provided for @passQueuedUntil.
  ///
  /// In en, this message translates to:
  /// **'With the pass you bought next, you can watch until {date}.'**
  String passQueuedUntil(String date);

  /// No description provided for @noPass.
  ///
  /// In en, this message translates to:
  /// **'You don\'t have a pass.'**
  String get noPass;

  /// No description provided for @passIntro.
  ///
  /// In en, this message translates to:
  /// **'A pass lets you watch everything on VeloraUG until it ends. You pay right here in the app, by mobile money or card, through Pesapal.'**
  String get passIntro;

  /// No description provided for @passChecking.
  ///
  /// In en, this message translates to:
  /// **'A payment is still being checked. It shows here once it has gone through.'**
  String get passChecking;

  /// No description provided for @passCouldNotLoad.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t check your pass.'**
  String get passCouldNotLoad;

  /// No description provided for @buyAPass.
  ///
  /// In en, this message translates to:
  /// **'Buy a pass'**
  String get buyAPass;

  /// No description provided for @buyAnotherPass.
  ///
  /// In en, this message translates to:
  /// **'Buy another pass'**
  String get buyAnotherPass;

  /// No description provided for @choosePass.
  ///
  /// In en, this message translates to:
  /// **'Choose a pass'**
  String get choosePass;

  /// No description provided for @passDay.
  ///
  /// In en, this message translates to:
  /// **'1 day'**
  String get passDay;

  /// No description provided for @passWeek.
  ///
  /// In en, this message translates to:
  /// **'1 week'**
  String get passWeek;

  /// No description provided for @passMonth.
  ///
  /// In en, this message translates to:
  /// **'1 month'**
  String get passMonth;

  /// No description provided for @passDays.
  ///
  /// In en, this message translates to:
  /// **'{days} days'**
  String passDays(int days);

  /// No description provided for @passPrice.
  ///
  /// In en, this message translates to:
  /// **'UGX {amount}'**
  String passPrice(String amount);

  /// No description provided for @noPassesForSale.
  ///
  /// In en, this message translates to:
  /// **'No passes are for sale right now.'**
  String get noPassesForSale;

  /// No description provided for @phoneForPayment.
  ///
  /// In en, this message translates to:
  /// **'Phone number'**
  String get phoneForPayment;

  /// No description provided for @phoneForPaymentHelp.
  ///
  /// In en, this message translates to:
  /// **'Pesapal needs a phone number or an email for your payment.'**
  String get phoneForPaymentHelp;

  /// No description provided for @phoneNotValid.
  ///
  /// In en, this message translates to:
  /// **'Enter a phone number, such as 0772 123 456.'**
  String get phoneNotValid;

  /// No description provided for @payWithPesapal.
  ///
  /// In en, this message translates to:
  /// **'Pay with Pesapal'**
  String get payWithPesapal;

  /// No description provided for @startingPayment.
  ///
  /// In en, this message translates to:
  /// **'Starting your payment'**
  String get startingPayment;

  /// No description provided for @finishPaying.
  ///
  /// In en, this message translates to:
  /// **'Finish paying in your browser'**
  String get finishPaying;

  /// No description provided for @finishPayingHelp.
  ///
  /// In en, this message translates to:
  /// **'Pesapal\'s page has opened in a new tab or in your browser. Come back here once you\'ve paid: this page checks by itself.'**
  String get finishPayingHelp;

  /// No description provided for @openPesapalAgain.
  ///
  /// In en, this message translates to:
  /// **'Open Pesapal again'**
  String get openPesapalAgain;

  /// No description provided for @payingTitle.
  ///
  /// In en, this message translates to:
  /// **'Pay for your plan'**
  String get payingTitle;

  /// No description provided for @payHereHelp.
  ///
  /// In en, this message translates to:
  /// **'Choose MTN Mobile Money, Airtel Money or a card below. For mobile money, enter your number, then approve the prompt on your phone with your PIN. This page moves on by itself once you\'ve paid.'**
  String get payHereHelp;

  /// No description provided for @paymentFormLabel.
  ///
  /// In en, this message translates to:
  /// **'Pesapal payment form'**
  String get paymentFormLabel;

  /// No description provided for @paymentFormCouldNotLoad.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load the payment form. Check your connection and try again.'**
  String get paymentFormCouldNotLoad;

  /// No description provided for @payInBrowser.
  ///
  /// In en, this message translates to:
  /// **'Pay in my browser instead'**
  String get payInBrowser;

  /// No description provided for @payHereAgain.
  ///
  /// In en, this message translates to:
  /// **'Pay here in the app'**
  String get payHereAgain;

  /// No description provided for @tryPayingAgain.
  ///
  /// In en, this message translates to:
  /// **'Try paying again'**
  String get tryPayingAgain;

  /// No description provided for @lastTryFailedHere.
  ///
  /// In en, this message translates to:
  /// **'That try didn\'t go through. You can try again below, with another number or a card, or choose a plan again.'**
  String get lastTryFailedHere;

  /// No description provided for @confirmingPaymentHelp.
  ///
  /// In en, this message translates to:
  /// **'Pesapal has finished. We\'re confirming your payment, which usually takes a few seconds.'**
  String get confirmingPaymentHelp;

  /// No description provided for @checkAgain.
  ///
  /// In en, this message translates to:
  /// **'Check again'**
  String get checkAgain;

  /// No description provided for @checkingPayment.
  ///
  /// In en, this message translates to:
  /// **'Checking your payment'**
  String get checkingPayment;

  /// No description provided for @paymentFailedTitle.
  ///
  /// In en, this message translates to:
  /// **'That payment didn\'t go through'**
  String get paymentFailedTitle;

  /// No description provided for @paymentFailedHelp.
  ///
  /// In en, this message translates to:
  /// **'You can try again, with another number or a card, or choose a pass again.'**
  String get paymentFailedHelp;

  /// No description provided for @paymentGivenUp.
  ///
  /// In en, this message translates to:
  /// **'This payment wasn\'t completed. Choose a pass to try again.'**
  String get paymentGivenUp;

  /// No description provided for @stillWaitingTitle.
  ///
  /// In en, this message translates to:
  /// **'Still waiting for Pesapal'**
  String get stillWaitingTitle;

  /// No description provided for @stillWaitingHelp.
  ///
  /// In en, this message translates to:
  /// **'We haven\'t heard from Pesapal yet. If you paid, your pass shows on the Account tab once it has been checked.'**
  String get stillWaitingHelp;

  /// No description provided for @passReadyTitle.
  ///
  /// In en, this message translates to:
  /// **'Your pass is ready'**
  String get passReadyTitle;

  /// No description provided for @passReadyUntil.
  ///
  /// In en, this message translates to:
  /// **'You can watch until {date}.'**
  String passReadyUntil(String date);

  /// No description provided for @carryOnWatching.
  ///
  /// In en, this message translates to:
  /// **'Carry on watching'**
  String get carryOnWatching;

  /// No description provided for @passNotForSale.
  ///
  /// In en, this message translates to:
  /// **'This pass isn\'t for sale any more. Choose another.'**
  String get passNotForSale;

  /// No description provided for @paymentsUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Payments aren\'t available right now. Try again in a few minutes.'**
  String get paymentsUnavailable;

  /// No description provided for @passSignInNeeded.
  ///
  /// In en, this message translates to:
  /// **'Sign in to buy a pass.'**
  String get passSignInNeeded;

  /// No description provided for @couldNotOpenPesapal.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t open your browser. You can pay here in the app instead.'**
  String get couldNotOpenPesapal;

  /// No description provided for @passNeededTitle.
  ///
  /// In en, this message translates to:
  /// **'You need a pass to watch'**
  String get passNeededTitle;

  /// No description provided for @passNeededMessage.
  ///
  /// In en, this message translates to:
  /// **'Buy a pass to watch everything on VeloraUG.'**
  String get passNeededMessage;

  /// No description provided for @passEndedTitle.
  ///
  /// In en, this message translates to:
  /// **'Your pass has ended'**
  String get passEndedTitle;

  /// No description provided for @passEndedMessage.
  ///
  /// In en, this message translates to:
  /// **'Buy another pass to carry on from where you were.'**
  String get passEndedMessage;

  /// No description provided for @passPrices.
  ///
  /// In en, this message translates to:
  /// **'Pass prices'**
  String get passPrices;

  /// No description provided for @passPricesIntro.
  ///
  /// In en, this message translates to:
  /// **'Prices are in Uganda shillings. Leave one empty to stop selling that pass.'**
  String get passPricesIntro;

  /// No description provided for @priceUgx.
  ///
  /// In en, this message translates to:
  /// **'Price for {pass} (UGX)'**
  String priceUgx(String pass);

  /// No description provided for @priceNotValid.
  ///
  /// In en, this message translates to:
  /// **'Enter a whole number from 500 to 10,000,000, or leave it empty.'**
  String get priceNotValid;

  /// No description provided for @savePrices.
  ///
  /// In en, this message translates to:
  /// **'Save prices'**
  String get savePrices;

  /// No description provided for @pricesSaved.
  ///
  /// In en, this message translates to:
  /// **'Prices saved.'**
  String get pricesSaved;

  /// No description provided for @choosePlanTitle.
  ///
  /// In en, this message translates to:
  /// **'Choose your plan'**
  String get choosePlanTitle;

  /// No description provided for @choosePlanIntro.
  ///
  /// In en, this message translates to:
  /// **'Every plan unlocks the whole VeloraUG catalogue. Pay once, right here in the app, with MTN Mobile Money, Airtel Money or a card. Nothing renews by itself.'**
  String get choosePlanIntro;

  /// No description provided for @mostPopular.
  ///
  /// In en, this message translates to:
  /// **'Most popular'**
  String get mostPopular;

  /// No description provided for @planDays.
  ///
  /// In en, this message translates to:
  /// **'{days, plural, =1{1 day} other{{days} days}}'**
  String planDays(int days);

  /// No description provided for @planDevices.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 registered device} other{{count} registered devices}}'**
  String planDevices(int count);

  /// No description provided for @planStreams.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 screen at a time} other{{count} screens at a time}}'**
  String planStreams(int count);

  /// No description provided for @planBenefitCatalogue.
  ///
  /// In en, this message translates to:
  /// **'Every published movie and series'**
  String get planBenefitCatalogue;

  /// No description provided for @planBenefitPlatforms.
  ///
  /// In en, this message translates to:
  /// **'Watch on the web and on Android'**
  String get planBenefitPlatforms;

  /// No description provided for @planBenefitNoRenewal.
  ///
  /// In en, this message translates to:
  /// **'No automatic renewal'**
  String get planBenefitNoRenewal;

  /// No description provided for @payPlan.
  ///
  /// In en, this message translates to:
  /// **'Pay {price}'**
  String payPlan(String price);

  /// No description provided for @planCardLabel.
  ///
  /// In en, this message translates to:
  /// **'{plan}, {price}, {duration}'**
  String planCardLabel(String plan, String price, String duration);

  /// No description provided for @planQueuedNote.
  ///
  /// In en, this message translates to:
  /// **'You have a plan running. A new one starts when it ends, so you keep every day you paid for.'**
  String get planQueuedNote;

  /// No description provided for @paymentSecureNote.
  ///
  /// In en, this message translates to:
  /// **'Payments are handled securely by Pesapal. VeloraUG never sees your mobile money PIN or card number.'**
  String get paymentSecureNote;

  /// No description provided for @tooManyAttempts.
  ///
  /// In en, this message translates to:
  /// **'Too many attempts. Wait a moment and try again.'**
  String get tooManyAttempts;

  /// No description provided for @myMembership.
  ///
  /// In en, this message translates to:
  /// **'My membership'**
  String get myMembership;

  /// No description provided for @membershipActive.
  ///
  /// In en, this message translates to:
  /// **'Active'**
  String get membershipActive;

  /// No description provided for @membershipNone.
  ///
  /// In en, this message translates to:
  /// **'No active plan'**
  String get membershipNone;

  /// No description provided for @membershipNoneHelp.
  ///
  /// In en, this message translates to:
  /// **'Choose a plan to start watching everything on VeloraUG.'**
  String get membershipNoneHelp;

  /// No description provided for @membershipChecking.
  ///
  /// In en, this message translates to:
  /// **'Payment being checked'**
  String get membershipChecking;

  /// No description provided for @membershipStarted.
  ///
  /// In en, this message translates to:
  /// **'Started {date}'**
  String membershipStarted(String date);

  /// No description provided for @membershipExpires.
  ///
  /// In en, this message translates to:
  /// **'Expires {date}'**
  String membershipExpires(String date);

  /// No description provided for @timeLeftDays.
  ///
  /// In en, this message translates to:
  /// **'{days, plural, =1{1 day left} other{{days} days left}}'**
  String timeLeftDays(int days);

  /// No description provided for @timeLeftHours.
  ///
  /// In en, this message translates to:
  /// **'{hours, plural, =1{1 hour left} other{{hours} hours left}}'**
  String timeLeftHours(int hours);

  /// No description provided for @timeLeftMinutes.
  ///
  /// In en, this message translates to:
  /// **'{minutes, plural, =1{1 minute left} other{{minutes} minutes left}}'**
  String timeLeftMinutes(int minutes);

  /// No description provided for @membershipQueued.
  ///
  /// In en, this message translates to:
  /// **'Next: {plan}, from {date}'**
  String membershipQueued(String plan, String date);

  /// No description provided for @renewPlan.
  ///
  /// In en, this message translates to:
  /// **'Renew'**
  String get renewPlan;

  /// No description provided for @changePlan.
  ///
  /// In en, this message translates to:
  /// **'Change plan'**
  String get changePlan;

  /// No description provided for @choosePlan.
  ///
  /// In en, this message translates to:
  /// **'Choose a plan'**
  String get choosePlan;

  /// No description provided for @myDevices.
  ///
  /// In en, this message translates to:
  /// **'My devices'**
  String get myDevices;

  /// No description provided for @devicesAllowance.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Your plan allows 1 registered device.} other{Your plan allows {count} registered devices.}}'**
  String devicesAllowance(int count);

  /// No description provided for @devicesNone.
  ///
  /// In en, this message translates to:
  /// **'No devices yet'**
  String get devicesNone;

  /// No description provided for @devicesOverLimit.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Your plan now allows 1 device. Remove the ones you no longer use to keep watching.} other{Your plan now allows {count} devices. Remove the ones you no longer use to keep watching.}}'**
  String devicesOverLimit(int count);

  /// No description provided for @devicesPolicy.
  ///
  /// In en, this message translates to:
  /// **'Removing a device frees its place at once. To stop sharing, up to 3 replacement devices can be added every 30 days.'**
  String get devicesPolicy;

  /// No description provided for @thisDevice.
  ///
  /// In en, this message translates to:
  /// **'This device'**
  String get thisDevice;

  /// No description provided for @lastActive.
  ///
  /// In en, this message translates to:
  /// **'Last active {date}'**
  String lastActive(String date);

  /// No description provided for @removeDevice.
  ///
  /// In en, this message translates to:
  /// **'Remove'**
  String get removeDevice;

  /// No description provided for @removeDeviceTitle.
  ///
  /// In en, this message translates to:
  /// **'Remove this device?'**
  String get removeDeviceTitle;

  /// No description provided for @removeDeviceMessage.
  ///
  /// In en, this message translates to:
  /// **'{device} stops playing within a minute. It can register again later, as a new device.'**
  String removeDeviceMessage(String device);

  /// No description provided for @deviceRemovedNotice.
  ///
  /// In en, this message translates to:
  /// **'Device removed.'**
  String get deviceRemovedNotice;

  /// No description provided for @renameDevice.
  ///
  /// In en, this message translates to:
  /// **'Rename'**
  String get renameDevice;

  /// No description provided for @deviceName.
  ///
  /// In en, this message translates to:
  /// **'Device name'**
  String get deviceName;

  /// No description provided for @deviceRenamed.
  ///
  /// In en, this message translates to:
  /// **'Name saved.'**
  String get deviceRenamed;

  /// No description provided for @platformWeb.
  ///
  /// In en, this message translates to:
  /// **'Web browser'**
  String get platformWeb;

  /// No description provided for @platformAndroid.
  ///
  /// In en, this message translates to:
  /// **'Android'**
  String get platformAndroid;

  /// No description provided for @platformOther.
  ///
  /// In en, this message translates to:
  /// **'Other device'**
  String get platformOther;

  /// No description provided for @devicesCouldNotLoad.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your devices.'**
  String get devicesCouldNotLoad;

  /// No description provided for @playingNow.
  ///
  /// In en, this message translates to:
  /// **'Playing now'**
  String get playingNow;

  /// No description provided for @playingOn.
  ///
  /// In en, this message translates to:
  /// **'On {device} since {time}'**
  String playingOn(String device, String time);

  /// No description provided for @stopPlayback.
  ///
  /// In en, this message translates to:
  /// **'Stop'**
  String get stopPlayback;

  /// No description provided for @sessionStoppedNotice.
  ///
  /// In en, this message translates to:
  /// **'Playback stopped on {device}.'**
  String sessionStoppedNotice(String device);

  /// No description provided for @paymentsHeading.
  ///
  /// In en, this message translates to:
  /// **'Payments'**
  String get paymentsHeading;

  /// No description provided for @paymentsNone.
  ///
  /// In en, this message translates to:
  /// **'No payments yet'**
  String get paymentsNone;

  /// No description provided for @paymentsCouldNotLoad.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your payments.'**
  String get paymentsCouldNotLoad;

  /// No description provided for @paymentStateCompleted.
  ///
  /// In en, this message translates to:
  /// **'Paid'**
  String get paymentStateCompleted;

  /// No description provided for @paymentStatePending.
  ///
  /// In en, this message translates to:
  /// **'Being checked'**
  String get paymentStatePending;

  /// No description provided for @paymentStateFailed.
  ///
  /// In en, this message translates to:
  /// **'Failed'**
  String get paymentStateFailed;

  /// No description provided for @paymentStateReversed.
  ///
  /// In en, this message translates to:
  /// **'Reversed'**
  String get paymentStateReversed;

  /// No description provided for @paymentStateAbandoned.
  ///
  /// In en, this message translates to:
  /// **'Not completed'**
  String get paymentStateAbandoned;

  /// No description provided for @paymentStateRefunded.
  ///
  /// In en, this message translates to:
  /// **'Refunded'**
  String get paymentStateRefunded;

  /// No description provided for @paymentReference.
  ///
  /// In en, this message translates to:
  /// **'Ref. {reference}'**
  String paymentReference(String reference);

  /// No description provided for @deviceLimitTitle.
  ///
  /// In en, this message translates to:
  /// **'Device limit reached'**
  String get deviceLimitTitle;

  /// No description provided for @deviceLimitMessage.
  ///
  /// In en, this message translates to:
  /// **'Every device your plan allows is registered. Remove one you no longer use, then try again.'**
  String get deviceLimitMessage;

  /// No description provided for @manageDevices.
  ///
  /// In en, this message translates to:
  /// **'Manage devices'**
  String get manageDevices;

  /// No description provided for @streamLimitTitle.
  ///
  /// In en, this message translates to:
  /// **'Playing on another device'**
  String get streamLimitTitle;

  /// No description provided for @streamLimitMessage.
  ///
  /// In en, this message translates to:
  /// **'Every screen your plan allows is in use. Stop playback on another device to watch here.'**
  String get streamLimitMessage;

  /// No description provided for @stopOnDeviceAndWatch.
  ///
  /// In en, this message translates to:
  /// **'Stop on {device} and watch here'**
  String stopOnDeviceAndWatch(String device);

  /// No description provided for @deviceSwitchLimitMessage.
  ///
  /// In en, this message translates to:
  /// **'This account has added too many new devices in the last 30 days. Keep watching on a registered device, or contact VeloraUG support.'**
  String get deviceSwitchLimitMessage;

  /// No description provided for @sessionEndedTitle.
  ///
  /// In en, this message translates to:
  /// **'Playback stopped'**
  String get sessionEndedTitle;

  /// No description provided for @sessionEndedMessage.
  ///
  /// In en, this message translates to:
  /// **'Playback was stopped from another device, or this device was removed.'**
  String get sessionEndedMessage;

  /// No description provided for @watchHereAgain.
  ///
  /// In en, this message translates to:
  /// **'Watch here again'**
  String get watchHereAgain;

  /// No description provided for @adminSubscriptions.
  ///
  /// In en, this message translates to:
  /// **'Subscriptions'**
  String get adminSubscriptions;

  /// No description provided for @adminOverview.
  ///
  /// In en, this message translates to:
  /// **'Overview'**
  String get adminOverview;

  /// No description provided for @metricActiveSubscribers.
  ///
  /// In en, this message translates to:
  /// **'Active subscribers'**
  String get metricActiveSubscribers;

  /// No description provided for @metricRevenue.
  ///
  /// In en, this message translates to:
  /// **'Revenue, last 30 days'**
  String get metricRevenue;

  /// No description provided for @metricFailed.
  ///
  /// In en, this message translates to:
  /// **'Failed, last 30 days'**
  String get metricFailed;

  /// No description provided for @metricReversed.
  ///
  /// In en, this message translates to:
  /// **'Reversed, last 30 days'**
  String get metricReversed;

  /// No description provided for @metricRefunded.
  ///
  /// In en, this message translates to:
  /// **'Refunded, last 30 days'**
  String get metricRefunded;

  /// No description provided for @metricPending.
  ///
  /// In en, this message translates to:
  /// **'Being checked now'**
  String get metricPending;

  /// No description provided for @metricDevices.
  ///
  /// In en, this message translates to:
  /// **'Registered devices'**
  String get metricDevices;

  /// No description provided for @metricPlaying.
  ///
  /// In en, this message translates to:
  /// **'Playing now'**
  String get metricPlaying;

  /// No description provided for @adminPlans.
  ///
  /// In en, this message translates to:
  /// **'Plans'**
  String get adminPlans;

  /// No description provided for @adminPlansIntro.
  ///
  /// In en, this message translates to:
  /// **'Prices are in whole Uganda shillings. A change applies to new payments only: what was already bought keeps its price, length and devices. Every change is recorded.'**
  String get adminPlansIntro;

  /// No description provided for @planOnSale.
  ///
  /// In en, this message translates to:
  /// **'On sale'**
  String get planOnSale;

  /// No description provided for @planFeatured.
  ///
  /// In en, this message translates to:
  /// **'Featured'**
  String get planFeatured;

  /// No description provided for @planLegacy.
  ///
  /// In en, this message translates to:
  /// **'Legacy pass, kept for history'**
  String get planLegacy;

  /// No description provided for @planSummary.
  ///
  /// In en, this message translates to:
  /// **'{duration} · {devices}'**
  String planSummary(String duration, String devices);

  /// No description provided for @savePlan.
  ///
  /// In en, this message translates to:
  /// **'Save'**
  String get savePlan;

  /// No description provided for @planSaved.
  ///
  /// In en, this message translates to:
  /// **'{plan} saved.'**
  String planSaved(String plan);

  /// No description provided for @adminPayments.
  ///
  /// In en, this message translates to:
  /// **'Payments'**
  String get adminPayments;

  /// No description provided for @paymentsFilterAll.
  ///
  /// In en, this message translates to:
  /// **'All'**
  String get paymentsFilterAll;

  /// No description provided for @adminSubscribers.
  ///
  /// In en, this message translates to:
  /// **'Active subscribers'**
  String get adminSubscribers;

  /// No description provided for @subscribersNone.
  ///
  /// In en, this message translates to:
  /// **'No one has an active plan.'**
  String get subscribersNone;

  /// No description provided for @subscriberLine.
  ///
  /// In en, this message translates to:
  /// **'{plan} until {date} · {devices}'**
  String subscriberLine(String plan, String date, String devices);

  /// No description provided for @adminDevicesOf.
  ///
  /// In en, this message translates to:
  /// **'Devices'**
  String get adminDevicesOf;

  /// No description provided for @markRefunded.
  ///
  /// In en, this message translates to:
  /// **'Mark refunded'**
  String get markRefunded;

  /// No description provided for @markRefundedTitle.
  ///
  /// In en, this message translates to:
  /// **'Mark this payment refunded?'**
  String get markRefundedTitle;

  /// No description provided for @markRefundedMessage.
  ///
  /// In en, this message translates to:
  /// **'Do this only after refunding {amount} in full on Pesapal: Pesapal never tells VeloraUG about refunds. The {plan} pass bought with it ends now for {customer}, and anything playing on it stops. This can\'t be undone.'**
  String markRefundedMessage(String plan, String amount, String customer);

  /// No description provided for @paymentRefundedNotice.
  ///
  /// In en, this message translates to:
  /// **'Marked refunded. Its pass has ended.'**
  String get paymentRefundedNotice;

  /// No description provided for @adminRemoveDeviceMessage.
  ///
  /// In en, this message translates to:
  /// **'{device} stops playing within a minute and its downloads are reset. The account holder can register it again, as a new device.'**
  String adminRemoveDeviceMessage(String device);

  /// No description provided for @priceHistory.
  ///
  /// In en, this message translates to:
  /// **'Price history'**
  String get priceHistory;

  /// No description provided for @priceChange.
  ///
  /// In en, this message translates to:
  /// **'{plan}: {from} to {to}'**
  String priceChange(String plan, String from, String to);

  /// No description provided for @noPrice.
  ///
  /// In en, this message translates to:
  /// **'no price'**
  String get noPrice;

  /// The Downloads tab, Android only.
  ///
  /// In en, this message translates to:
  /// **'Downloads'**
  String get downloads;

  /// No description provided for @download.
  ///
  /// In en, this message translates to:
  /// **'Download'**
  String get download;

  /// Screen reader label and tooltip.
  ///
  /// In en, this message translates to:
  /// **'Download season {season}, episode {episode}'**
  String downloadEpisode(int season, int episode);

  /// No description provided for @downloadPreparing.
  ///
  /// In en, this message translates to:
  /// **'Getting the download ready…'**
  String get downloadPreparing;

  /// No description provided for @downloadChooseQuality.
  ///
  /// In en, this message translates to:
  /// **'Download quality'**
  String get downloadChooseQuality;

  /// No description provided for @downloadKeepPhone.
  ///
  /// In en, this message translates to:
  /// **'Saved to your phone\'s Downloads/VeloraUG folder. It\'s yours to keep, and plays in any video player.'**
  String get downloadKeepPhone;

  /// No description provided for @downloadKeepBrowser.
  ///
  /// In en, this message translates to:
  /// **'Your browser saves it to your computer\'s Downloads folder. It\'s yours to keep, and plays in any video player.'**
  String get downloadKeepBrowser;

  /// An estimated download size, such as About 1.2 GB.
  ///
  /// In en, this message translates to:
  /// **'About {size}'**
  String downloadAbout(String size);

  /// No description provided for @sizeGb.
  ///
  /// In en, this message translates to:
  /// **'{size} GB'**
  String sizeGb(String size);

  /// No description provided for @sizeMb.
  ///
  /// In en, this message translates to:
  /// **'{size} MB'**
  String sizeMb(String size);

  /// Shown when Android starts a download.
  ///
  /// In en, this message translates to:
  /// **'Downloading {name}.'**
  String downloadStartedPhone(String name);

  /// Shown when the browser starts a download.
  ///
  /// In en, this message translates to:
  /// **'Your browser is saving {name}.'**
  String downloadStartedBrowser(String name);

  /// No description provided for @downloadCouldNotStart.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t start the download'**
  String get downloadCouldNotStart;

  /// No description provided for @downloadNotReady.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be downloaded yet. Try again later.'**
  String get downloadNotReady;

  /// No description provided for @downloadNoPermission.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG needs permission to save to your phone\'s storage. Allow it, then try again.'**
  String get downloadNoPermission;

  /// No description provided for @downloadStartFailed.
  ///
  /// In en, this message translates to:
  /// **'Your phone couldn\'t start the download. Try again.'**
  String get downloadStartFailed;

  /// No description provided for @downloadingPercent.
  ///
  /// In en, this message translates to:
  /// **'Downloading {percent}%'**
  String downloadingPercent(int percent);

  /// No description provided for @downloadQueued.
  ///
  /// In en, this message translates to:
  /// **'Waiting to download'**
  String get downloadQueued;

  /// No description provided for @downloadPaused.
  ///
  /// In en, this message translates to:
  /// **'Waiting for a connection'**
  String get downloadPaused;

  /// No description provided for @downloaded.
  ///
  /// In en, this message translates to:
  /// **'Downloaded'**
  String get downloaded;

  /// No description provided for @downloadFailed.
  ///
  /// In en, this message translates to:
  /// **'Download failed'**
  String get downloadFailed;

  /// No description provided for @downloadNoRoom.
  ///
  /// In en, this message translates to:
  /// **'Your phone is full. Free up some room, then download it again.'**
  String get downloadNoRoom;

  /// No description provided for @openDownload.
  ///
  /// In en, this message translates to:
  /// **'Open'**
  String get openDownload;

  /// Screen reader label.
  ///
  /// In en, this message translates to:
  /// **'Open {title}'**
  String openDownloadNamed(String title);

  /// No description provided for @openDownloadFailed.
  ///
  /// In en, this message translates to:
  /// **'This file can\'t be opened. It may have been deleted, or no app on this phone plays videos.'**
  String get openDownloadFailed;

  /// No description provided for @downloadAgain.
  ///
  /// In en, this message translates to:
  /// **'Download again'**
  String get downloadAgain;

  /// No description provided for @deleteDownload.
  ///
  /// In en, this message translates to:
  /// **'Delete download'**
  String get deleteDownload;

  /// No description provided for @deleteDownloadTitle.
  ///
  /// In en, this message translates to:
  /// **'Delete this download?'**
  String get deleteDownloadTitle;

  /// No description provided for @deleteDownloadMessage.
  ///
  /// In en, this message translates to:
  /// **'{name} will be deleted from your phone.'**
  String deleteDownloadMessage(String name);

  /// No description provided for @delete.
  ///
  /// In en, this message translates to:
  /// **'Delete'**
  String get delete;

  /// No description provided for @downloadsEmptyTitle.
  ///
  /// In en, this message translates to:
  /// **'No downloads yet'**
  String get downloadsEmptyTitle;

  /// No description provided for @downloadsEmptyMessage.
  ///
  /// In en, this message translates to:
  /// **'Download movies and episodes to keep them on your phone. Look for Download on a movie or an episode.'**
  String get downloadsEmptyMessage;

  /// No description provided for @downloadsUsed.
  ///
  /// In en, this message translates to:
  /// **'{size} on this phone'**
  String downloadsUsed(String size);

  /// No description provided for @downloadsFolderNote.
  ///
  /// In en, this message translates to:
  /// **'Downloads are saved to your phone\'s Downloads/VeloraUG folder. They\'re yours to keep, and play in any video player, even without VeloraUG.'**
  String get downloadsFolderNote;

  /// Screen reader label for the startup loading ring.
  ///
  /// In en, this message translates to:
  /// **'Starting VeloraUG'**
  String get startingApp;

  /// Navigation destination: narrow the catalogue by type, genre, VJ and language.
  ///
  /// In en, this message translates to:
  /// **'Filter'**
  String get filter;

  /// Home shortcut to the Search screen.
  ///
  /// In en, this message translates to:
  /// **'Search titles'**
  String get searchShortcut;

  /// Screen reader label while Home loads its genre, VJ and language rows.
  ///
  /// In en, this message translates to:
  /// **'Loading more rows…'**
  String get loadingMoreShelves;

  /// Filter screen heading.
  ///
  /// In en, this message translates to:
  /// **'Filter'**
  String get filterHeading;

  /// Filter screen introduction.
  ///
  /// In en, this message translates to:
  /// **'Choose what to show, then see every title that matches.'**
  String get filterIntro;

  /// Filter section: movies, series or both.
  ///
  /// In en, this message translates to:
  /// **'Type'**
  String get filterType;

  /// Filter choice: movies and series.
  ///
  /// In en, this message translates to:
  /// **'All'**
  String get filterAll;

  /// Filter section heading.
  ///
  /// In en, this message translates to:
  /// **'Genre'**
  String get filterGenre;

  /// Filter choice: no genre chosen.
  ///
  /// In en, this message translates to:
  /// **'Any genre'**
  String get filterAnyGenre;

  /// Filter section heading: the VJ who translated the title.
  ///
  /// In en, this message translates to:
  /// **'VJ'**
  String get filterVj;

  /// Filter choice: no VJ chosen.
  ///
  /// In en, this message translates to:
  /// **'Any VJ'**
  String get filterAnyVj;

  /// Filter section heading.
  ///
  /// In en, this message translates to:
  /// **'Language'**
  String get filterLanguage;

  /// Filter choice: no language chosen.
  ///
  /// In en, this message translates to:
  /// **'Any language'**
  String get filterAnyLanguage;

  /// Button: clears every filter choice.
  ///
  /// In en, this message translates to:
  /// **'Clear'**
  String get filterClear;

  /// Button: shows the titles matching the filter.
  ///
  /// In en, this message translates to:
  /// **'Show results'**
  String get filterShowResults;

  /// Results page title when no filter is chosen.
  ///
  /// In en, this message translates to:
  /// **'All titles'**
  String get filterAllTitles;

  /// Error title when a filter list fails to load.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load {filter} choices'**
  String filterOptionsFailed(String filter);

  /// Screen reader label while a filter list loads.
  ///
  /// In en, this message translates to:
  /// **'Loading {filter} choices'**
  String filterOptionsLoading(String filter);

  /// Badge on a movie edition's page.
  ///
  /// In en, this message translates to:
  /// **'Movie'**
  String get movieBadge;

  /// Heading above a title's overview.
  ///
  /// In en, this message translates to:
  /// **'Storyline'**
  String get storyline;

  /// Button: shows the whole storyline.
  ///
  /// In en, this message translates to:
  /// **'Read more'**
  String get readMore;

  /// Button: shortens the storyline again.
  ///
  /// In en, this message translates to:
  /// **'Show less'**
  String get readLess;

  /// A download running before its size is known.
  ///
  /// In en, this message translates to:
  /// **'Downloading'**
  String get downloadingStarted;

  /// A download Android paused after a failed connection, which it retries by itself.
  ///
  /// In en, this message translates to:
  /// **'Waiting to try again'**
  String get downloadWaitingToRetry;

  /// A download Android paused for another reason.
  ///
  /// In en, this message translates to:
  /// **'Paused'**
  String get downloadPausedOther;

  /// How much of a download has arrived, such as "120 MB of 700 MB".
  ///
  /// In en, this message translates to:
  /// **'{done} of {total}'**
  String downloadBytesOf(String done, String total);

  /// Downloads group: queued, downloading or paused.
  ///
  /// In en, this message translates to:
  /// **'In progress'**
  String get downloadsInProgress;

  /// Downloads group: finished downloads.
  ///
  /// In en, this message translates to:
  /// **'Completed'**
  String get downloadsCompleted;

  /// Downloads group: downloads that stopped with an error.
  ///
  /// In en, this message translates to:
  /// **'Failed'**
  String get downloadsFailed;

  /// A downloads group heading with how many it has.
  ///
  /// In en, this message translates to:
  /// **'{group} ({count})'**
  String downloadsGroup(String group, int count);

  /// Account row help for Downloads.
  ///
  /// In en, this message translates to:
  /// **'Movies and episodes saved on this phone'**
  String get downloadsRowHelp;

  /// Account group heading.
  ///
  /// In en, this message translates to:
  /// **'Membership'**
  String get membershipGroup;

  /// Account group heading: downloads, history and notifications.
  ///
  /// In en, this message translates to:
  /// **'Your library'**
  String get libraryGroup;

  /// Account group heading: profile, status, settings.
  ///
  /// In en, this message translates to:
  /// **'Account'**
  String get accountGroup;

  /// Account row and page title.
  ///
  /// In en, this message translates to:
  /// **'Plans & membership'**
  String get plansTitle;

  /// Account row help for plans.
  ///
  /// In en, this message translates to:
  /// **'Your plan, when it ends, renewing or changing'**
  String get plansRowHelp;

  /// Account row and page title.
  ///
  /// In en, this message translates to:
  /// **'Payments'**
  String get payments;

  /// Account row and page title.
  ///
  /// In en, this message translates to:
  /// **'Watch history'**
  String get historyTitle;

  /// Account row and page title: the in-app inbox.
  ///
  /// In en, this message translates to:
  /// **'Notifications'**
  String get notificationsTitle;

  /// Account row and page title.
  ///
  /// In en, this message translates to:
  /// **'Profile'**
  String get profileTitle;

  /// Account row and page title.
  ///
  /// In en, this message translates to:
  /// **'Settings'**
  String get settingsTitle;

  /// Account row and page title: deleting the account.
  ///
  /// In en, this message translates to:
  /// **'Danger zone'**
  String get dangerZoneTitle;

  /// Shown on an account page that needs a sign-in.
  ///
  /// In en, this message translates to:
  /// **'Sign in to see this page.'**
  String get signInToSeeThis;

  /// Title on a page that exists only on Android.
  ///
  /// In en, this message translates to:
  /// **'Only in the Android app'**
  String get androidOnlyTitle;

  /// Message on a page that exists only on Android.
  ///
  /// In en, this message translates to:
  /// **'Open VeloraUG on your Android phone to use this.'**
  String get androidOnlyMessage;

  /// Watch history introduction.
  ///
  /// In en, this message translates to:
  /// **'What you watched with this account, latest first.'**
  String get historyIntro;

  /// Watch history empty state title.
  ///
  /// In en, this message translates to:
  /// **'Nothing watched yet'**
  String get historyEmptyTitle;

  /// Watch history empty state message.
  ///
  /// In en, this message translates to:
  /// **'Movies and episodes you watch appear here. Downloads played in your phone\'s own player aren\'t included.'**
  String get historyEmptyMessage;

  /// Watch history error title.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your history'**
  String get historyLoadFailed;

  /// When a title was last watched, such as "Watched 24 Nov 2026, 14:05".
  ///
  /// In en, this message translates to:
  /// **'Watched {when}'**
  String watchedAt(String when);

  /// Notifications introduction.
  ///
  /// In en, this message translates to:
  /// **'Updates about your payments, plan and devices from the last 90 days.'**
  String get notificationsIntro;

  /// Notifications empty state title.
  ///
  /// In en, this message translates to:
  /// **'No notifications'**
  String get notificationsEmptyTitle;

  /// Notifications empty state message.
  ///
  /// In en, this message translates to:
  /// **'When something changes on your account, such as a payment going through, it shows here.'**
  String get notificationsEmptyMessage;

  /// Notifications error title.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your notifications'**
  String get notificationsLoadFailed;

  /// How many notifications are unread.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 unread} other{{count} unread}}'**
  String notificationsUnread(int count);

  /// Confirms clearing a list, in a dialog.
  ///
  /// In en, this message translates to:
  /// **'Clear'**
  String get clear;

  /// Button on the watch history page.
  ///
  /// In en, this message translates to:
  /// **'Clear history'**
  String get clearHistory;

  /// Dialog title before clearing the watch history.
  ///
  /// In en, this message translates to:
  /// **'Clear your watch history?'**
  String get clearHistoryTitle;

  /// Dialog message before clearing the watch history.
  ///
  /// In en, this message translates to:
  /// **'Everything you watched, and where you stopped, is removed on all your devices. This can\'t be undone.'**
  String get clearHistoryMessage;

  /// Shown once the watch history is cleared.
  ///
  /// In en, this message translates to:
  /// **'Watch history cleared.'**
  String get historyCleared;

  /// Button in the notifications inbox.
  ///
  /// In en, this message translates to:
  /// **'Clear all'**
  String get clearNotifications;

  /// Dialog title before clearing the notifications.
  ///
  /// In en, this message translates to:
  /// **'Clear your notifications?'**
  String get clearNotificationsTitle;

  /// Dialog message before clearing the notifications.
  ///
  /// In en, this message translates to:
  /// **'They\'re removed from this list on all your devices. New ones still appear here.'**
  String get clearNotificationsMessage;

  /// Shown once the notifications are cleared.
  ///
  /// In en, this message translates to:
  /// **'Notifications cleared.'**
  String get notificationsCleared;

  /// Page and row title: what the viewer downloaded on every device.
  ///
  /// In en, this message translates to:
  /// **'Download history'**
  String get downloadHistoryTitle;

  /// Line under the Download history row in the account hub.
  ///
  /// In en, this message translates to:
  /// **'What you downloaded, on all your devices'**
  String get downloadHistoryRowHelp;

  /// Download history page intro.
  ///
  /// In en, this message translates to:
  /// **'Movies and episodes you downloaded with a plan, on any of your devices, latest first.'**
  String get downloadHistoryIntro;

  /// Download history empty state title.
  ///
  /// In en, this message translates to:
  /// **'No downloads yet'**
  String get downloadHistoryEmptyTitle;

  /// Download history empty state message.
  ///
  /// In en, this message translates to:
  /// **'Movies and episodes you download with a plan appear here.'**
  String get downloadHistoryEmptyMessage;

  /// Download history error title.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your download history'**
  String get downloadHistoryLoadFailed;

  /// When and where a title was downloaded, such as "Downloaded on Phone, 24 Nov 2026, 14:05".
  ///
  /// In en, this message translates to:
  /// **'Downloaded on {device}, {when}'**
  String downloadedOnDevice(String device, String when);

  /// When a title was downloaded, such as "Downloaded 24 Nov 2026, 14:05".
  ///
  /// In en, this message translates to:
  /// **'Downloaded {when}'**
  String downloadedAt(String when);

  /// A downloaded title that isn't published any more.
  ///
  /// In en, this message translates to:
  /// **'No longer available to watch'**
  String get downloadNoLongerAvailable;

  /// Button on the download history page.
  ///
  /// In en, this message translates to:
  /// **'Clear history'**
  String get clearDownloadHistory;

  /// Dialog title before clearing the download history.
  ///
  /// In en, this message translates to:
  /// **'Clear your download history?'**
  String get clearDownloadHistoryTitle;

  /// Dialog message before clearing the download history.
  ///
  /// In en, this message translates to:
  /// **'The list is emptied on all your devices. Your downloaded files stay where they are, and they still count towards your plan\'s downloads.'**
  String get clearDownloadHistoryMessage;

  /// Shown once the download history is cleared.
  ///
  /// In en, this message translates to:
  /// **'Download history cleared.'**
  String get downloadHistoryCleared;

  /// Button on the phone's Downloads page: removes finished and failed downloads from the list.
  ///
  /// In en, this message translates to:
  /// **'Clear list'**
  String get clearDownloadsList;

  /// Dialog title before clearing the phone's Downloads list.
  ///
  /// In en, this message translates to:
  /// **'Clear finished downloads from this list?'**
  String get clearDownloadsListTitle;

  /// Dialog message before clearing the phone's Downloads list.
  ///
  /// In en, this message translates to:
  /// **'Finished and failed downloads leave this list. Your files stay in Downloads/VeloraUG, and still play in any video player.'**
  String get clearDownloadsListMessage;

  /// Button in the notifications inbox.
  ///
  /// In en, this message translates to:
  /// **'Mark all as read'**
  String get markAllRead;

  /// Marks an unread notification.
  ///
  /// In en, this message translates to:
  /// **'Unread'**
  String get unread;

  /// Stands in for a plan name the server didn't give.
  ///
  /// In en, this message translates to:
  /// **'your plan'**
  String get yourPlan;

  /// Stands in for a device name the server didn't give.
  ///
  /// In en, this message translates to:
  /// **'A device'**
  String get aDevice;

  /// Notification title.
  ///
  /// In en, this message translates to:
  /// **'Payment confirmed'**
  String get noticePaymentCompletedTitle;

  /// Notification body.
  ///
  /// In en, this message translates to:
  /// **'Your payment for {plan} went through.'**
  String noticePaymentCompletedBody(String plan);

  /// Notification title.
  ///
  /// In en, this message translates to:
  /// **'Payment refunded'**
  String get noticePaymentRefundedTitle;

  /// Notification body.
  ///
  /// In en, this message translates to:
  /// **'Your payment for {plan} was refunded, and its plan has ended.'**
  String noticePaymentRefundedBody(String plan);

  /// Notification title.
  ///
  /// In en, this message translates to:
  /// **'Plan ending soon'**
  String get noticePassEndingTitle;

  /// Notification body.
  ///
  /// In en, this message translates to:
  /// **'{plan} ends within 3 days. Renew to keep watching.'**
  String noticePassEndingBody(String plan);

  /// Notification title.
  ///
  /// In en, this message translates to:
  /// **'Plan ended'**
  String get noticePassEndedTitle;

  /// Notification body.
  ///
  /// In en, this message translates to:
  /// **'{plan} has ended.'**
  String noticePassEndedBody(String plan);

  /// Notification title.
  ///
  /// In en, this message translates to:
  /// **'Device removed'**
  String get noticeDeviceRemovedTitle;

  /// Notification body.
  ///
  /// In en, this message translates to:
  /// **'{device} was removed from your account by VeloraUG.'**
  String noticeDeviceRemovedBody(String device);

  /// Account status card: the sign-in account.
  ///
  /// In en, this message translates to:
  /// **'Sign-in'**
  String get statusSignIn;

  /// Sign-in status badge.
  ///
  /// In en, this message translates to:
  /// **'Email verified'**
  String get emailVerified;

  /// Sign-in status badge.
  ///
  /// In en, this message translates to:
  /// **'Email not verified'**
  String get emailNotVerified;

  /// Sign-in status badge when the provider didn't say.
  ///
  /// In en, this message translates to:
  /// **'Email verification unknown'**
  String get emailVerificationUnknown;

  /// Where the sign-in status comes from.
  ///
  /// In en, this message translates to:
  /// **'From your sign-in provider, when you last signed in.'**
  String get statusFromSignIn;

  /// Settings group heading.
  ///
  /// In en, this message translates to:
  /// **'Security and notifications'**
  String get securityGroup;

  /// Settings group heading.
  ///
  /// In en, this message translates to:
  /// **'About'**
  String get aboutGroup;

  /// Settings row help.
  ///
  /// In en, this message translates to:
  /// **'See and remove the devices signed in to your plan'**
  String get myDevicesRowHelp;

  /// Settings switch: ask for the phone's screen lock or biometrics to open VeloraUG.
  ///
  /// In en, this message translates to:
  /// **'App lock'**
  String get appLockTitle;

  /// App lock help.
  ///
  /// In en, this message translates to:
  /// **'Ask for your fingerprint, face or phone\'s screen lock to open VeloraUG.'**
  String get appLockHelp;

  /// App lock unavailable.
  ///
  /// In en, this message translates to:
  /// **'Set up a screen lock in your phone settings, then return here and try again.'**
  String get appLockUnavailable;

  /// App lock switch result.
  ///
  /// In en, this message translates to:
  /// **'Not changed: the check was cancelled.'**
  String get appLockNotChanged;

  /// App lock check failed.
  ///
  /// In en, this message translates to:
  /// **'That didn\'t work. Try again.'**
  String get appLockFailed;

  /// App lock check locked out.
  ///
  /// In en, this message translates to:
  /// **'Too many tries. Wait a moment, then try again.'**
  String get appLockLockedOut;

  /// App lock check cancelled on the lock screen.
  ///
  /// In en, this message translates to:
  /// **'Cancelled. Tap Unlock to try again.'**
  String get appLockCancelled;

  /// The reason Android's prompt shows when unlocking.
  ///
  /// In en, this message translates to:
  /// **'Unlock VeloraUG'**
  String get appLockReasonUnlock;

  /// The reason Android's prompt shows when turning App lock on.
  ///
  /// In en, this message translates to:
  /// **'Confirm to turn on App lock'**
  String get appLockReasonTurnOn;

  /// The reason Android's prompt shows when turning App lock off.
  ///
  /// In en, this message translates to:
  /// **'Confirm to turn off App lock'**
  String get appLockReasonTurnOff;

  /// Lock screen title.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG is locked'**
  String get appLockLockedTitle;

  /// Lock screen message.
  ///
  /// In en, this message translates to:
  /// **'Use your fingerprint, face or phone\'s screen lock to open it.'**
  String get appLockLockedMessage;

  /// Lock screen button.
  ///
  /// In en, this message translates to:
  /// **'Unlock'**
  String get appLockUnlock;

  /// Lock screen button while the prompt shows.
  ///
  /// In en, this message translates to:
  /// **'Checking…'**
  String get appLockChecking;

  /// Signs out of the account while the installation stays locked.
  ///
  /// In en, this message translates to:
  /// **'Can\'t unlock? Sign out'**
  String get appLockSignOutInstead;

  /// Settings switch.
  ///
  /// In en, this message translates to:
  /// **'Push notifications'**
  String get pushTitle;

  /// Push notifications on the web.
  ///
  /// In en, this message translates to:
  /// **'Push notifications are only offered in the Android app.'**
  String get pushNotOnWeb;

  /// Settings row.
  ///
  /// In en, this message translates to:
  /// **'Reset password'**
  String get passwordResetTitle;

  /// Settings row help.
  ///
  /// In en, this message translates to:
  /// **'Opens the VeloraUG sign-in page, which emails you a code.'**
  String get passwordResetHelp;

  /// Settings row help when unavailable.
  ///
  /// In en, this message translates to:
  /// **'Password reset isn\'t set up in this version of the app.'**
  String get passwordResetUnavailable;

  /// Settings row.
  ///
  /// In en, this message translates to:
  /// **'Share VeloraUG'**
  String get shareApp;

  /// Text shared with the app link.
  ///
  /// In en, this message translates to:
  /// **'Watch Luganda-translated movies and series on VeloraUG: {link}'**
  String shareAppText(String link);

  /// Snack bar after copying the app link.
  ///
  /// In en, this message translates to:
  /// **'Link copied.'**
  String get shareAppCopied;

  /// Settings row help when unavailable.
  ///
  /// In en, this message translates to:
  /// **'Sharing isn\'t set up in this version of the app.'**
  String get shareAppUnavailable;

  /// Tooltip: copies the app link.
  ///
  /// In en, this message translates to:
  /// **'Copy link'**
  String get copyLink;

  /// Settings row.
  ///
  /// In en, this message translates to:
  /// **'Rate on Google Play'**
  String get rateOnPlay;

  /// Settings row help when no listing is set.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG isn\'t on Google Play yet.'**
  String get rateOnPlayUnavailable;

  /// Settings row.
  ///
  /// In en, this message translates to:
  /// **'Privacy policy'**
  String get privacyPolicy;

  /// Settings row help when no policy address is set.
  ///
  /// In en, this message translates to:
  /// **'The privacy policy isn\'t published in the app yet.'**
  String get privacyPolicyUnavailable;

  /// Snack bar when a link fails to open.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t open the link.'**
  String get linkCouldNotOpen;

  /// Danger zone introduction.
  ///
  /// In en, this message translates to:
  /// **'Permanently delete your VeloraUG account. This can\'t be undone.'**
  String get dangerZoneIntro;

  /// Danger zone heading.
  ///
  /// In en, this message translates to:
  /// **'What is deleted'**
  String get deletionWhatGoes;

  /// What deletion removes.
  ///
  /// In en, this message translates to:
  /// **'Your profile and display name'**
  String get deletionGoesProfile;

  /// What deletion removes.
  ///
  /// In en, this message translates to:
  /// **'Your watch history and notification read marks'**
  String get deletionGoesHistory;

  /// What deletion removes.
  ///
  /// In en, this message translates to:
  /// **'Your registered devices, and anything playing on them'**
  String get deletionGoesDevices;

  /// What deletion removes.
  ///
  /// In en, this message translates to:
  /// **'Your sign-in account, so you can no longer sign in with it'**
  String get deletionGoesSignIn;

  /// Danger zone heading.
  ///
  /// In en, this message translates to:
  /// **'What is kept'**
  String get deletionWhatStays;

  /// What deletion keeps.
  ///
  /// In en, this message translates to:
  /// **'Records of your payments, which the law and payment checks require'**
  String get deletionStaysPayments;

  /// What deletion keeps.
  ///
  /// In en, this message translates to:
  /// **'Files already downloaded to this phone\'s Downloads folder: they are yours'**
  String get deletionStaysDownloads;

  /// What deletion keeps.
  ///
  /// In en, this message translates to:
  /// **'Time left on a plan is not refunded by deleting'**
  String get deletionStaysPlan;

  /// Danger zone checkbox.
  ///
  /// In en, this message translates to:
  /// **'I understand that my account will be deleted permanently.'**
  String get deletionUnderstand;

  /// Danger zone button.
  ///
  /// In en, this message translates to:
  /// **'Delete my account'**
  String get deleteAccountButton;

  /// Danger zone button after a deletion stopped part way.
  ///
  /// In en, this message translates to:
  /// **'Finish deleting my account'**
  String get deletionTryAgain;

  /// Danger zone button while deleting.
  ///
  /// In en, this message translates to:
  /// **'Deleting…'**
  String get deletingAccount;

  /// Final confirmation title.
  ///
  /// In en, this message translates to:
  /// **'Delete your account?'**
  String get deleteAccountConfirmTitle;

  /// Final confirmation message.
  ///
  /// In en, this message translates to:
  /// **'You\'ll be asked to sign in again to confirm it\'s you. Then your account is deleted for good.'**
  String get deleteAccountConfirmMessage;

  /// Final confirmation button.
  ///
  /// In en, this message translates to:
  /// **'Delete'**
  String get deleteAccountConfirmButton;

  /// Shown once the server confirms the deletion.
  ///
  /// In en, this message translates to:
  /// **'Your account has been deleted.'**
  String get deletionDone;

  /// Danger zone: a deletion stopped part way.
  ///
  /// In en, this message translates to:
  /// **'A deletion you started didn\'t finish. Nothing more was removed. You can finish it now.'**
  String get deletionPendingHelp;

  /// Danger zone error title.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t check account deletion'**
  String get deletionStatusFailed;

  /// Danger zone when the server can't delete accounts.
  ///
  /// In en, this message translates to:
  /// **'Account deletion isn\'t available yet'**
  String get deletionUnavailableTitle;

  /// Danger zone when the server can't delete accounts.
  ///
  /// In en, this message translates to:
  /// **'Deleting an account from the app isn\'t switched on yet. Nothing has been changed.'**
  String get deletionUnavailableMessage;

  /// A deletion that stopped part way.
  ///
  /// In en, this message translates to:
  /// **'Your account couldn\'t be deleted completely. Try again: nothing more is removed until you do.'**
  String get deletionIncompleteMessage;

  /// The server needs a recent sign-in.
  ///
  /// In en, this message translates to:
  /// **'Sign in again to confirm it\'s you.'**
  String get reauthNeeded;

  /// The confirming sign-in was cancelled or failed.
  ///
  /// In en, this message translates to:
  /// **'The sign-in didn\'t finish, so nothing was deleted.'**
  String get reauthFailed;

  /// The confirming sign-in was someone else.
  ///
  /// In en, this message translates to:
  /// **'You signed in with a different account, so nothing was deleted.'**
  String get reauthDifferentAccount;

  /// No description provided for @watchListTitle.
  ///
  /// In en, this message translates to:
  /// **'Watch List'**
  String get watchListTitle;

  /// No description provided for @watchListAdd.
  ///
  /// In en, this message translates to:
  /// **'Add to Watch List'**
  String get watchListAdd;

  /// No description provided for @watchListRemove.
  ///
  /// In en, this message translates to:
  /// **'Remove from Watch List'**
  String get watchListRemove;

  /// No description provided for @watchListRetry.
  ///
  /// In en, this message translates to:
  /// **'Retry Watch List'**
  String get watchListRetry;

  /// No description provided for @watchListLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your Watch List'**
  String get watchListLoadFailed;

  /// No description provided for @watchListEmpty.
  ///
  /// In en, this message translates to:
  /// **'Your Watch List is empty'**
  String get watchListEmpty;

  /// No description provided for @watchListEmptyHelp.
  ///
  /// In en, this message translates to:
  /// **'Add movies or episodes to watch later.'**
  String get watchListEmptyHelp;

  /// No description provided for @reuseMovieQueryLength.
  ///
  /// In en, this message translates to:
  /// **'Enter 2 to 120 characters to search.'**
  String get reuseMovieQueryLength;

  /// TMDB's rating out of 10, beside a star, such as 7.4.
  ///
  /// In en, this message translates to:
  /// **'{rating}'**
  String ratingValue(double rating);

  /// How many TMDB votes a rating is from, shortened, such as 1.2K votes.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 vote} other{{count} votes}}'**
  String ratingVotes(int count);

  /// Read out for a rating on a poster.
  ///
  /// In en, this message translates to:
  /// **'Rated {rating} out of 10 on TMDB'**
  String ratingSemantics(double rating);

  /// Read out for a rating on an edition's page.
  ///
  /// In en, this message translates to:
  /// **'Rated {rating} out of 10 on TMDB, from {count, plural, =1{1 vote} other{{count} votes}}'**
  String ratingSemanticsWithVotes(double rating, int count);

  /// Above the title in Home's hero, and read as its heading.
  ///
  /// In en, this message translates to:
  /// **'Recently added'**
  String get heroEyebrow;

  /// No description provided for @heroRegion.
  ///
  /// In en, this message translates to:
  /// **'Recently added titles, slideshow'**
  String get heroRegion;

  /// A dot under Home's hero, read out by screen readers.
  ///
  /// In en, this message translates to:
  /// **'Show title {number} of {count}'**
  String heroSlide(int number, int count);

  /// No description provided for @heroPause.
  ///
  /// In en, this message translates to:
  /// **'Pause slideshow'**
  String get heroPause;

  /// No description provided for @heroPlay.
  ///
  /// In en, this message translates to:
  /// **'Play slideshow'**
  String get heroPlay;

  /// No description provided for @watchNow.
  ///
  /// In en, this message translates to:
  /// **'Watch now'**
  String get watchNow;

  /// No description provided for @heroDetails.
  ///
  /// In en, this message translates to:
  /// **'Details'**
  String get heroDetails;

  /// Home's hero, for a movie already in the viewer's Watch List. Pressing it removes the movie.
  ///
  /// In en, this message translates to:
  /// **'In Watch List'**
  String get heroInWatchList;

  /// No description provided for @railsHeading.
  ///
  /// In en, this message translates to:
  /// **'More like this'**
  String get railsHeading;

  /// Read before the chips that choose which rails show.
  ///
  /// In en, this message translates to:
  /// **'Show'**
  String get railsFilters;

  /// No description provided for @railsAll.
  ///
  /// In en, this message translates to:
  /// **'All'**
  String get railsAll;

  /// No description provided for @railsSameVj.
  ///
  /// In en, this message translates to:
  /// **'Same VJ'**
  String get railsSameVj;

  /// No description provided for @railsSameGenre.
  ///
  /// In en, this message translates to:
  /// **'Same genre'**
  String get railsSameGenre;

  /// No description provided for @railsTopRated.
  ///
  /// In en, this message translates to:
  /// **'Top rated'**
  String get railsTopRated;

  /// No description provided for @railsNew.
  ///
  /// In en, this message translates to:
  /// **'New'**
  String get railsNew;

  /// No description provided for @railMoreFromVj.
  ///
  /// In en, this message translates to:
  /// **'More from {vj}'**
  String railMoreFromVj(String vj);

  /// No description provided for @railMoreFromThisVj.
  ///
  /// In en, this message translates to:
  /// **'More from this VJ'**
  String get railMoreFromThisVj;

  /// No description provided for @railRecommended.
  ///
  /// In en, this message translates to:
  /// **'Recommended for you'**
  String get railRecommended;

  /// No description provided for @railRecommendedSeries.
  ///
  /// In en, this message translates to:
  /// **'Recommended series'**
  String get railRecommendedSeries;

  /// No description provided for @railMostPopular.
  ///
  /// In en, this message translates to:
  /// **'Most popular'**
  String get railMostPopular;

  /// No description provided for @railTrendingSeries.
  ///
  /// In en, this message translates to:
  /// **'Trending series'**
  String get railTrendingSeries;

  /// No description provided for @railTopRated.
  ///
  /// In en, this message translates to:
  /// **'Top rated'**
  String get railTopRated;

  /// No description provided for @railRecentlyAdded.
  ///
  /// In en, this message translates to:
  /// **'Recently added'**
  String get railRecentlyAdded;

  /// No description provided for @railNewEpisodes.
  ///
  /// In en, this message translates to:
  /// **'New episodes this week'**
  String get railNewEpisodes;

  /// No description provided for @railBecauseYouWatched.
  ///
  /// In en, this message translates to:
  /// **'Because you watched {title}'**
  String railBecauseYouWatched(String title);

  /// No description provided for @railsLoadFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load more titles'**
  String get railsLoadFailed;

  /// No description provided for @categoriesSection.
  ///
  /// In en, this message translates to:
  /// **'Categories'**
  String get categoriesSection;

  /// No description provided for @categoriesIntro.
  ///
  /// In en, this message translates to:
  /// **'Optional. Viewers can browse by category, such as Indian or Kids. Each change is saved straight away.'**
  String get categoriesIntro;

  /// No description provided for @categoryField.
  ///
  /// In en, this message translates to:
  /// **'Add a category'**
  String get categoryField;

  /// No description provided for @categoryHint.
  ///
  /// In en, this message translates to:
  /// **'Type a name, then Enter or a comma'**
  String get categoryHint;

  /// No description provided for @categoryCount.
  ///
  /// In en, this message translates to:
  /// **'{count} of {max}'**
  String categoryCount(int count, int max);

  /// No description provided for @categoryTooLong.
  ///
  /// In en, this message translates to:
  /// **'A category is at most {max} characters'**
  String categoryTooLong(int max);

  /// No description provided for @categoriesFull.
  ///
  /// In en, this message translates to:
  /// **'A title has at most {max} categories. Remove one to add another.'**
  String categoriesFull(int max);

  /// No description provided for @categoryRemove.
  ///
  /// In en, this message translates to:
  /// **'Remove {name}'**
  String categoryRemove(String name);

  /// No description provided for @categoriesNone.
  ///
  /// In en, this message translates to:
  /// **'No categories yet.'**
  String get categoriesNone;

  /// No description provided for @categoriesSaved.
  ///
  /// In en, this message translates to:
  /// **'Categories saved'**
  String get categoriesSaved;

  /// No description provided for @indianMovies.
  ///
  /// In en, this message translates to:
  /// **'Indian Movies'**
  String get indianMovies;

  /// No description provided for @filterCategory.
  ///
  /// In en, this message translates to:
  /// **'Category'**
  String get filterCategory;

  /// No description provided for @filterAnyCategory.
  ///
  /// In en, this message translates to:
  /// **'Any category'**
  String get filterAnyCategory;

  /// No description provided for @hubNoPlan.
  ///
  /// In en, this message translates to:
  /// **'No plan · Choose a plan'**
  String get hubNoPlan;

  /// No description provided for @notificationsNew.
  ///
  /// In en, this message translates to:
  /// **'{count} new'**
  String notificationsNew(int count);

  /// No description provided for @devicesNoneHelp.
  ///
  /// In en, this message translates to:
  /// **'A device registers itself the first time it plays a title.'**
  String get devicesNoneHelp;

  /// No description provided for @paymentsNoneHelp.
  ///
  /// In en, this message translates to:
  /// **'When you buy a plan, the payment shows here.'**
  String get paymentsNoneHelp;

  /// No description provided for @pushComingSoon.
  ///
  /// In en, this message translates to:
  /// **'Coming soon. Notifications still arrive in your inbox.'**
  String get pushComingSoon;

  /// No description provided for @downloadFailedTryAgain.
  ///
  /// In en, this message translates to:
  /// **'Download failed. Tap to try again'**
  String get downloadFailedTryAgain;

  /// No description provided for @episodeRowTitle.
  ///
  /// In en, this message translates to:
  /// **'{episode} · {title}'**
  String episodeRowTitle(int episode, String title);

  /// No description provided for @episodeChip.
  ///
  /// In en, this message translates to:
  /// **'E{episode}'**
  String episodeChip(int episode);

  /// No description provided for @episodeWatched.
  ///
  /// In en, this message translates to:
  /// **'Watched'**
  String get episodeWatched;

  /// No description provided for @minutesLeft.
  ///
  /// In en, this message translates to:
  /// **'{minutes} min left'**
  String minutesLeft(int minutes);

  /// No description provided for @percentWatched.
  ///
  /// In en, this message translates to:
  /// **'{percent}% watched'**
  String percentWatched(int percent);

  /// No description provided for @pauseAll.
  ///
  /// In en, this message translates to:
  /// **'Pause all'**
  String get pauseAll;

  /// No description provided for @resumeAll.
  ///
  /// In en, this message translates to:
  /// **'Resume all'**
  String get resumeAll;

  /// No description provided for @removeAll.
  ///
  /// In en, this message translates to:
  /// **'Remove all'**
  String get removeAll;

  /// No description provided for @uploadsSummary.
  ///
  /// In en, this message translates to:
  /// **'{running} running · {finished} of {total} finished'**
  String uploadsSummary(int running, int finished, int total);

  /// No description provided for @removeAllUploadsTitle.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Remove 1 upload?} other{Remove all {count} uploads?}}'**
  String removeAllUploadsTitle(int count);

  /// No description provided for @removeAllUploadsMessage.
  ///
  /// In en, this message translates to:
  /// **'Each stops, and the part it uploaded is deleted from the server. Finished uploads are cleared from the list. Their drafts stay in Drafts.'**
  String get removeAllUploadsMessage;

  /// No description provided for @typeToConfirm.
  ///
  /// In en, this message translates to:
  /// **'Type {word} to confirm'**
  String typeToConfirm(String word);

  /// No description provided for @stageQueued.
  ///
  /// In en, this message translates to:
  /// **'Waiting to convert'**
  String get stageQueued;

  /// No description provided for @stageChecking.
  ///
  /// In en, this message translates to:
  /// **'Checking the file'**
  String get stageChecking;

  /// No description provided for @stageConverting.
  ///
  /// In en, this message translates to:
  /// **'Converting'**
  String get stageConverting;

  /// No description provided for @stageSending.
  ///
  /// In en, this message translates to:
  /// **'Sending to the server'**
  String get stageSending;

  /// No description provided for @stageQueuePosition.
  ///
  /// In en, this message translates to:
  /// **'Number {position} in line'**
  String stageQueuePosition(int position);

  /// No description provided for @stageCheckingHelp.
  ///
  /// In en, this message translates to:
  /// **'Takes a few seconds'**
  String get stageCheckingHelp;

  /// No description provided for @stageProgressLabel.
  ///
  /// In en, this message translates to:
  /// **'{video}: {stage}'**
  String stageProgressLabel(String video, String stage);

  /// No description provided for @deletePermanently.
  ///
  /// In en, this message translates to:
  /// **'Delete permanently'**
  String get deletePermanently;

  /// No description provided for @deleteDraftTitle.
  ///
  /// In en, this message translates to:
  /// **'Delete “{title}”?'**
  String deleteDraftTitle(String title);

  /// No description provided for @deleteDraftMessage.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be undone. The draft, its details and every video uploaded for it are deleted from VeloraUG and the server. Uploads of it from this browser are stopped.'**
  String get deleteDraftMessage;

  /// No description provided for @draftDeleted.
  ///
  /// In en, this message translates to:
  /// **'“{title}” deleted'**
  String draftDeleted(String title);

  /// No description provided for @deleteAllDrafts.
  ///
  /// In en, this message translates to:
  /// **'Delete all drafts'**
  String get deleteAllDrafts;

  /// No description provided for @deleteAllDraftsTitle.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Delete 1 draft?} other{Delete all {count} drafts?}}'**
  String deleteAllDraftsTitle(int count);

  /// No description provided for @deleteAllDraftsMessage.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be undone. Every draft, with its details and videos, is deleted from VeloraUG and the server, including drafts still uploading. Published and hidden titles stay.'**
  String get deleteAllDraftsMessage;

  /// No description provided for @draftsDeleted.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{No drafts to delete} =1{1 draft deleted} other{{count} drafts deleted}}'**
  String draftsDeleted(int count);

  /// No description provided for @noDraftsReadyMessage.
  ///
  /// In en, this message translates to:
  /// **'Nothing has finished uploading yet. Drafts still uploading are below.'**
  String get noDraftsReadyMessage;

  /// No description provided for @andMoreVideos.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{and 1 more video} other{and {count} more videos}}'**
  String andMoreVideos(int count);

  /// No description provided for @episodesStillUploading.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 video still uploading} other{{count} videos still uploading}}'**
  String episodesStillUploading(int count);

  /// No description provided for @moreActions.
  ///
  /// In en, this message translates to:
  /// **'More actions'**
  String get moreActions;

  /// No description provided for @incompleteUploadsTitle.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 draft still uploading} other{{count} drafts still uploading}}'**
  String incompleteUploadsTitle(int count);

  /// No description provided for @incompleteUploadsIntro.
  ///
  /// In en, this message translates to:
  /// **'Listed with the rest once their video has finished uploading.'**
  String get incompleteUploadsIntro;

  /// No description provided for @goToUploads.
  ///
  /// In en, this message translates to:
  /// **'Go to Uploads'**
  String get goToUploads;

  /// No description provided for @incompleteUploadingHere.
  ///
  /// In en, this message translates to:
  /// **'Uploading from this browser: {percent}%'**
  String incompleteUploadingHere(int percent);

  /// No description provided for @incompleteUploadingElsewhere.
  ///
  /// In en, this message translates to:
  /// **'Uploading from somewhere else, or stopped part way'**
  String get incompleteUploadingElsewhere;

  /// No description provided for @incompleteWaitingForVideo.
  ///
  /// In en, this message translates to:
  /// **'Waiting for its video'**
  String get incompleteWaitingForVideo;

  /// No description provided for @createDraft.
  ///
  /// In en, this message translates to:
  /// **'Create draft'**
  String get createDraft;

  /// No description provided for @newDraftScreenIntro.
  ///
  /// In en, this message translates to:
  /// **'Everything here is saved when you create the draft. Only the title and VJ are needed now: the rest can be added in the draft later.'**
  String get newDraftScreenIntro;

  /// No description provided for @newDraftWhat.
  ///
  /// In en, this message translates to:
  /// **'Movie or series'**
  String get newDraftWhat;

  /// No description provided for @titleAndVj.
  ///
  /// In en, this message translates to:
  /// **'Title and VJ'**
  String get titleAndVj;

  /// No description provided for @newDraftVjHelp.
  ///
  /// In en, this message translates to:
  /// **'Credited when the draft is made. Check it: a wrong credit, once published, harms a VJ.'**
  String get newDraftVjHelp;

  /// No description provided for @detailsFromTmdb.
  ///
  /// In en, this message translates to:
  /// **'Find on TMDB'**
  String get detailsFromTmdb;

  /// No description provided for @detailsLater.
  ///
  /// In en, this message translates to:
  /// **'Later'**
  String get detailsLater;

  /// No description provided for @detailsFromTmdbHelp.
  ///
  /// In en, this message translates to:
  /// **'TMDB is searched with the title and year. A clear match fills in the details and poster; otherwise the draft lists what it found to choose from.'**
  String get detailsFromTmdbHelp;

  /// No description provided for @detailsTypedHelp.
  ///
  /// In en, this message translates to:
  /// **'For a title TMDB doesn\'t have. Upload a poster too.'**
  String get detailsTypedHelp;

  /// No description provided for @detailsLaterHelp.
  ///
  /// In en, this message translates to:
  /// **'TMDB is searched once the video is ready, as for uploads.'**
  String get detailsLaterHelp;

  /// No description provided for @changePoster.
  ///
  /// In en, this message translates to:
  /// **'Choose another poster'**
  String get changePoster;

  /// No description provided for @newDraftPosterHelp.
  ///
  /// In en, this message translates to:
  /// **'Optional. JPEG, PNG or WebP, up to 2 MB. Without one, choose from TMDB\'s posters in the draft.'**
  String get newDraftPosterHelp;

  /// No description provided for @episodeVideo.
  ///
  /// In en, this message translates to:
  /// **'Episode video'**
  String get episodeVideo;

  /// No description provided for @newDraftVideoHelp.
  ///
  /// In en, this message translates to:
  /// **'Choose the video to upload it from this browser, with the draft\'s own key. Without one, you get an upload key to give whoever has the file.'**
  String get newDraftVideoHelp;

  /// No description provided for @newDraftVideoQueued.
  ///
  /// In en, this message translates to:
  /// **'It uploads in the Uploads tab once the draft is created. You can pause or resume it there.'**
  String get newDraftVideoQueued;

  /// No description provided for @newDraftKeyOnly.
  ///
  /// In en, this message translates to:
  /// **'Uploading isn\'t set up in this browser. You get an upload key to give whoever has the file.'**
  String get newDraftKeyOnly;

  /// No description provided for @newDraftMade.
  ///
  /// In en, this message translates to:
  /// **'Draft created'**
  String get newDraftMade;

  /// No description provided for @newDraftMadeUploading.
  ///
  /// In en, this message translates to:
  /// **'Draft created. Its video is uploading.'**
  String get newDraftMadeUploading;

  /// No description provided for @newDraftMadeWithProblems.
  ///
  /// In en, this message translates to:
  /// **'Draft created, but some parts weren\'t saved. Add them in the draft:\n{problems}'**
  String newDraftMadeWithProblems(String problems);

  /// No description provided for @adminLibrary.
  ///
  /// In en, this message translates to:
  /// **'Library'**
  String get adminLibrary;

  /// No description provided for @adminLibraryIntro.
  ///
  /// In en, this message translates to:
  /// **'Every title viewers can see, or once could. Open one to change its details, or hide, withdraw or delete it.'**
  String get adminLibraryIntro;

  /// No description provided for @libraryAll.
  ///
  /// In en, this message translates to:
  /// **'All'**
  String get libraryAll;

  /// No description provided for @librarySearch.
  ///
  /// In en, this message translates to:
  /// **'Search titles and VJs'**
  String get librarySearch;

  /// No description provided for @libraryCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{No titles} =1{1 title} other{{count} titles}}'**
  String libraryCount(int count);

  /// No description provided for @libraryEmptyTitle.
  ///
  /// In en, this message translates to:
  /// **'Nothing here yet'**
  String get libraryEmptyTitle;

  /// No description provided for @libraryEmptyMessage.
  ///
  /// In en, this message translates to:
  /// **'Titles appear here once they are published.'**
  String get libraryEmptyMessage;

  /// No description provided for @libraryNoMatches.
  ///
  /// In en, this message translates to:
  /// **'No titles match. Try other words or filters.'**
  String get libraryNoMatches;

  /// No description provided for @loadMore.
  ///
  /// In en, this message translates to:
  /// **'Show more ({count} left)'**
  String loadMore(int count);

  /// No description provided for @seriesPlural.
  ///
  /// In en, this message translates to:
  /// **'Series'**
  String get seriesPlural;

  /// No description provided for @sortBy.
  ///
  /// In en, this message translates to:
  /// **'Sort by'**
  String get sortBy;

  /// No description provided for @sortNewest.
  ///
  /// In en, this message translates to:
  /// **'Newest'**
  String get sortNewest;

  /// No description provided for @sortOldest.
  ///
  /// In en, this message translates to:
  /// **'Oldest'**
  String get sortOldest;

  /// No description provided for @sortTitle.
  ///
  /// In en, this message translates to:
  /// **'Title, A to Z'**
  String get sortTitle;

  /// No description provided for @sortViewers.
  ///
  /// In en, this message translates to:
  /// **'Most viewers'**
  String get sortViewers;

  /// No description provided for @sortUpdated.
  ///
  /// In en, this message translates to:
  /// **'Recently changed'**
  String get sortUpdated;

  /// No description provided for @statusWithdrawn.
  ///
  /// In en, this message translates to:
  /// **'Withdrawn'**
  String get statusWithdrawn;

  /// No description provided for @publishedOn.
  ///
  /// In en, this message translates to:
  /// **'Published {date}'**
  String publishedOn(String date);

  /// No description provided for @viewersLately.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 viewer in {days} days} other{{count} viewers in {days} days}}'**
  String viewersLately(int count, int days);

  /// No description provided for @episodeCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 episode} other{{count} episodes}}'**
  String episodeCount(int count);

  /// No description provided for @hiddenEpisodeCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 hidden} other{{count} hidden}}'**
  String hiddenEpisodeCount(int count);

  /// No description provided for @selectTitle.
  ///
  /// In en, this message translates to:
  /// **'Select {title}'**
  String selectTitle(String title);

  /// No description provided for @selectAllShown.
  ///
  /// In en, this message translates to:
  /// **'Select every title shown'**
  String get selectAllShown;

  /// No description provided for @selectedCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 selected} other{{count} selected}}'**
  String selectedCount(int count);

  /// No description provided for @clearSelection.
  ///
  /// In en, this message translates to:
  /// **'Clear selection'**
  String get clearSelection;

  /// No description provided for @editTitle.
  ///
  /// In en, this message translates to:
  /// **'Edit'**
  String get editTitle;

  /// No description provided for @changeVj.
  ///
  /// In en, this message translates to:
  /// **'Change VJ'**
  String get changeVj;

  /// No description provided for @showAgain.
  ///
  /// In en, this message translates to:
  /// **'Show again'**
  String get showAgain;

  /// No description provided for @shownAgain.
  ///
  /// In en, this message translates to:
  /// **'“{title}” is showing again'**
  String shownAgain(String title);

  /// No description provided for @withdraw.
  ///
  /// In en, this message translates to:
  /// **'Withdraw'**
  String get withdraw;

  /// No description provided for @withdrawTitle.
  ///
  /// In en, this message translates to:
  /// **'Withdraw “{title}”?'**
  String withdrawTitle(String title);

  /// No description provided for @withdrawManyTitle.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Withdraw 1 title?} other{Withdraw {count} titles?}}'**
  String withdrawManyTitle(int count);

  /// No description provided for @withdrawMessage.
  ///
  /// In en, this message translates to:
  /// **'Viewers stop seeing it at once: it leaves every list, search and Continue watching. Nothing is deleted. It goes back to Drafts, and Show again brings it back. Copies viewers already downloaded are theirs, and can\'t be taken back.'**
  String get withdrawMessage;

  /// No description provided for @withdrawnNow.
  ///
  /// In en, this message translates to:
  /// **'“{title}” withdrawn to Drafts'**
  String withdrawnNow(String title);

  /// No description provided for @hideManyTitle.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Hide 1 title?} other{Hide {count} titles?}}'**
  String hideManyTitle(int count);

  /// No description provided for @creditManyTitle.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Credit 1 title to…} other{Credit {count} titles to…}}'**
  String creditManyTitle(int count);

  /// No description provided for @creditManyMessage.
  ///
  /// In en, this message translates to:
  /// **'A wrong credit, published, harms a VJ. Check each title first.'**
  String get creditManyMessage;

  /// No description provided for @bulkChanged.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{Nothing changed.} =1{1 title changed.} other{{count} titles changed.}}'**
  String bulkChanged(int count);

  /// No description provided for @bulkSkipped.
  ///
  /// In en, this message translates to:
  /// **'Skipped:\n{list}'**
  String bulkSkipped(String list);

  /// No description provided for @deletePublishedMessage.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be undone. It disappears for viewers at once, and its details and every video are deleted from VeloraUG and the server. Copies viewers already downloaded are theirs, and can\'t be taken back. To take it down for now instead, hide or withdraw it.'**
  String get deletePublishedMessage;

  /// No description provided for @hiddenExplained.
  ///
  /// In en, this message translates to:
  /// **'Hidden: viewers can\'t see it. Show again puts it back as it was.'**
  String get hiddenExplained;

  /// No description provided for @withdrawnExplained.
  ///
  /// In en, this message translates to:
  /// **'Withdrawn: back to a draft, once published. Show again publishes it again, in its old place among the newest.'**
  String get withdrawnExplained;

  /// No description provided for @viewerDetails.
  ///
  /// In en, this message translates to:
  /// **'What viewers see'**
  String get viewerDetails;

  /// No description provided for @viewerDetailsIntro.
  ///
  /// In en, this message translates to:
  /// **'This title\'s own details, shown over TMDB\'s or the typed-in ones. Leave one empty to show those instead. Other VJs\' editions of the same film keep theirs.'**
  String get viewerDetailsIntro;

  /// No description provided for @descriptionForViewers.
  ///
  /// In en, this message translates to:
  /// **'Description'**
  String get descriptionForViewers;

  /// No description provided for @descriptionHelp.
  ///
  /// In en, this message translates to:
  /// **'Empty: the description shown greyed out is used.'**
  String get descriptionHelp;

  /// No description provided for @descriptionHelpNoSource.
  ///
  /// In en, this message translates to:
  /// **'Up to 5,000 characters.'**
  String get descriptionHelpNoSource;

  /// No description provided for @trailerAddress.
  ///
  /// In en, this message translates to:
  /// **'Trailer, a YouTube address'**
  String get trailerAddress;

  /// No description provided for @trailerHelp.
  ///
  /// In en, this message translates to:
  /// **'Empty: TMDB\'s trailer is used.'**
  String get trailerHelp;

  /// No description provided for @trailerHelpNoSource.
  ///
  /// In en, this message translates to:
  /// **'Empty: no trailer is shown.'**
  String get trailerHelpNoSource;

  /// No description provided for @backdrop.
  ///
  /// In en, this message translates to:
  /// **'Backdrop'**
  String get backdrop;

  /// No description provided for @backdropOwn.
  ///
  /// In en, this message translates to:
  /// **'This title\'s own backdrop.'**
  String get backdropOwn;

  /// No description provided for @backdropFromSource.
  ///
  /// In en, this message translates to:
  /// **'TMDB\'s backdrop. Upload one to use your own.'**
  String get backdropFromSource;

  /// No description provided for @backdropNone.
  ///
  /// In en, this message translates to:
  /// **'No backdrop. Upload one: 16 by 9, up to 2 MB.'**
  String get backdropNone;

  /// No description provided for @uploadBackdrop.
  ///
  /// In en, this message translates to:
  /// **'Upload a backdrop'**
  String get uploadBackdrop;

  /// No description provided for @useSourceBackdrop.
  ///
  /// In en, this message translates to:
  /// **'Use TMDB\'s instead'**
  String get useSourceBackdrop;

  /// No description provided for @backdropSaved.
  ///
  /// In en, this message translates to:
  /// **'Backdrop saved'**
  String get backdropSaved;

  /// No description provided for @backdropRemoved.
  ///
  /// In en, this message translates to:
  /// **'Back to TMDB\'s backdrop'**
  String get backdropRemoved;

  /// No description provided for @saveDetails.
  ///
  /// In en, this message translates to:
  /// **'Save details'**
  String get saveDetails;

  /// No description provided for @detailsSaved.
  ///
  /// In en, this message translates to:
  /// **'Details saved'**
  String get detailsSaved;

  /// No description provided for @episodeActions.
  ///
  /// In en, this message translates to:
  /// **'Actions for {episode}'**
  String episodeActions(String episode);

  /// No description provided for @editEpisode.
  ///
  /// In en, this message translates to:
  /// **'Edit episode'**
  String get editEpisode;

  /// No description provided for @editEpisodeHelp.
  ///
  /// In en, this message translates to:
  /// **'A number another episode has swaps the two, to put them in order.'**
  String get editEpisodeHelp;

  /// No description provided for @episodeSaved.
  ///
  /// In en, this message translates to:
  /// **'Episode saved'**
  String get episodeSaved;

  /// No description provided for @hideEpisode.
  ///
  /// In en, this message translates to:
  /// **'Hide episode'**
  String get hideEpisode;

  /// No description provided for @showEpisode.
  ///
  /// In en, this message translates to:
  /// **'Show episode'**
  String get showEpisode;

  /// No description provided for @episodeHidden.
  ///
  /// In en, this message translates to:
  /// **'Episode hidden'**
  String get episodeHidden;

  /// No description provided for @episodeShown.
  ///
  /// In en, this message translates to:
  /// **'Episode showing again'**
  String get episodeShown;

  /// No description provided for @withdrawEpisode.
  ///
  /// In en, this message translates to:
  /// **'Withdraw episode'**
  String get withdrawEpisode;

  /// No description provided for @withdrawEpisodeTitle.
  ///
  /// In en, this message translates to:
  /// **'Withdraw {episode}?'**
  String withdrawEpisodeTitle(String episode);

  /// No description provided for @withdrawEpisodeMessage.
  ///
  /// In en, this message translates to:
  /// **'Viewers stop seeing it, and it waits for approval in Drafts again. Nothing is deleted.'**
  String get withdrawEpisodeMessage;

  /// No description provided for @episodeWithdrawn.
  ///
  /// In en, this message translates to:
  /// **'Episode withdrawn to Drafts'**
  String get episodeWithdrawn;

  /// No description provided for @deleteEpisodeTitle.
  ///
  /// In en, this message translates to:
  /// **'Delete {episode}?'**
  String deleteEpisodeTitle(String episode);

  /// No description provided for @deleteEpisodeMessage.
  ///
  /// In en, this message translates to:
  /// **'This can\'t be undone. The episode and its video are deleted from VeloraUG and the server. The rest of the series stays.'**
  String get deleteEpisodeMessage;

  /// No description provided for @episodeDeleted.
  ///
  /// In en, this message translates to:
  /// **'Episode deleted'**
  String get episodeDeleted;

  /// No description provided for @searchVjs.
  ///
  /// In en, this message translates to:
  /// **'Search VJs and their spellings'**
  String get searchVjs;

  /// No description provided for @vjCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{No VJs match} =1{1 VJ} other{{count} VJs}}'**
  String vjCount(int count);

  /// No description provided for @vjActive.
  ///
  /// In en, this message translates to:
  /// **'Active'**
  String get vjActive;

  /// No description provided for @vjInactive.
  ///
  /// In en, this message translates to:
  /// **'Inactive'**
  String get vjInactive;

  /// No description provided for @vjFeatured.
  ///
  /// In en, this message translates to:
  /// **'Featured'**
  String get vjFeatured;

  /// No description provided for @vjPlace.
  ///
  /// In en, this message translates to:
  /// **'Place {place}'**
  String vjPlace(int place);

  /// No description provided for @sortName.
  ///
  /// In en, this message translates to:
  /// **'Name'**
  String get sortName;

  /// No description provided for @sortMostTitles.
  ///
  /// In en, this message translates to:
  /// **'Most titles'**
  String get sortMostTitles;

  /// No description provided for @sortAppOrder.
  ///
  /// In en, this message translates to:
  /// **'As in the app'**
  String get sortAppOrder;

  /// No description provided for @hiddenTitleCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 hidden} other{{count} hidden}}'**
  String hiddenTitleCount(int count);

  /// No description provided for @draftCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 draft} other{{count} drafts}}'**
  String draftCount(int count);

  /// No description provided for @vjProfile.
  ///
  /// In en, this message translates to:
  /// **'Profile'**
  String get vjProfile;

  /// No description provided for @vjNoBioYet.
  ///
  /// In en, this message translates to:
  /// **'No bio yet. Edit to add one.'**
  String get vjNoBioYet;

  /// No description provided for @vjNoLinks.
  ///
  /// In en, this message translates to:
  /// **'No links yet.'**
  String get vjNoLinks;

  /// No description provided for @website.
  ///
  /// In en, this message translates to:
  /// **'Website'**
  String get website;

  /// No description provided for @makeInactive.
  ///
  /// In en, this message translates to:
  /// **'Make inactive'**
  String get makeInactive;

  /// No description provided for @makeActive.
  ///
  /// In en, this message translates to:
  /// **'Make active'**
  String get makeActive;

  /// No description provided for @deactivateVjTitle.
  ///
  /// In en, this message translates to:
  /// **'Make {name} inactive?'**
  String deactivateVjTitle(String name);

  /// No description provided for @deactivateVjMessage.
  ///
  /// In en, this message translates to:
  /// **'They leave the app\'s VJ list, and their page can\'t be found. Their titles stay, still credited to them, and can still be watched. Make them active again at any time.'**
  String get deactivateVjMessage;

  /// No description provided for @vjActivated.
  ///
  /// In en, this message translates to:
  /// **'{name} is active'**
  String vjActivated(String name);

  /// No description provided for @vjDeactivated.
  ///
  /// In en, this message translates to:
  /// **'{name} is inactive'**
  String vjDeactivated(String name);

  /// No description provided for @mergeVj.
  ///
  /// In en, this message translates to:
  /// **'Merge into another VJ'**
  String get mergeVj;

  /// No description provided for @mergeVjTitle.
  ///
  /// In en, this message translates to:
  /// **'Merge {name} into…'**
  String mergeVjTitle(String name);

  /// No description provided for @mergeVjChoose.
  ///
  /// In en, this message translates to:
  /// **'Choose the VJ who stays. This one\'s titles move to them.'**
  String get mergeVjChoose;

  /// No description provided for @mergeVjConfirmTitle.
  ///
  /// In en, this message translates to:
  /// **'Merge {from} into {into}?'**
  String mergeVjConfirmTitle(String from, String into);

  /// No description provided for @mergeVjConfirmMessage.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{{from} has no titles.} =1{{from}\'s 1 title moves to {into}.} other{All {count} of {from}\'s titles move to {into}.}} {from} is then deleted, and their name kept as one of {into}\'s other spellings. This can\'t be undone.'**
  String mergeVjConfirmMessage(int count, String from, String into);

  /// No description provided for @vjMerged.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 title moved to {name}} other{{count} titles moved to {name}}}'**
  String vjMerged(int count, String name);

  /// No description provided for @deleteVjTitle.
  ///
  /// In en, this message translates to:
  /// **'Delete {name}?'**
  String deleteVjTitle(String name);

  /// No description provided for @deleteVjMessage.
  ///
  /// In en, this message translates to:
  /// **'They have no titles. This can\'t be undone.'**
  String get deleteVjMessage;

  /// No description provided for @vjDeleted.
  ///
  /// In en, this message translates to:
  /// **'{name} deleted'**
  String vjDeleted(String name);

  /// No description provided for @vjTitles.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{Titles} =1{1 title in the Library} other{{count} titles in the Library}}'**
  String vjTitles(int count);

  /// No description provided for @vjNoTitles.
  ///
  /// In en, this message translates to:
  /// **'Nothing published, hidden or withdrawn yet.'**
  String get vjNoTitles;

  /// No description provided for @vjDraftsElsewhere.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{And 1 draft, in Drafts.} other{And {count} drafts, in Drafts.}}'**
  String vjDraftsElsewhere(int count);

  /// No description provided for @vjMoreInLibrary.
  ///
  /// In en, this message translates to:
  /// **'And {count} more: filter the Library by this VJ.'**
  String vjMoreInLibrary(int count);

  /// No description provided for @vjInTheApp.
  ///
  /// In en, this message translates to:
  /// **'In the app'**
  String get vjInTheApp;

  /// No description provided for @vjFeaturedHelp.
  ///
  /// In en, this message translates to:
  /// **'Listed first among VJs.'**
  String get vjFeaturedHelp;

  /// No description provided for @vjPlaceLabel.
  ///
  /// In en, this message translates to:
  /// **'Place in the list (optional)'**
  String get vjPlaceLabel;

  /// No description provided for @vjPlaceHelp.
  ///
  /// In en, this message translates to:
  /// **'1 comes first, after featured VJs. Empty: by name, after those with a place.'**
  String get vjPlaceHelp;

  /// No description provided for @vjLinks.
  ///
  /// In en, this message translates to:
  /// **'Links'**
  String get vjLinks;

  /// No description provided for @linkMustBeHttps.
  ///
  /// In en, this message translates to:
  /// **'Give the whole address, starting https://'**
  String get linkMustBeHttps;

  /// No description provided for @vjFollowOn.
  ///
  /// In en, this message translates to:
  /// **'{name} on {site}'**
  String vjFollowOn(String name, String site);

  /// No description provided for @adminSubscriptionsIntro.
  ///
  /// In en, this message translates to:
  /// **'Money, subscribers and every payment. A payment not paid within {minutes} minutes is checked with Pesapal and, if still unpaid, shown as expired.'**
  String adminSubscriptionsIntro(int minutes);

  /// No description provided for @metricRevenueToday.
  ///
  /// In en, this message translates to:
  /// **'Taken today'**
  String get metricRevenueToday;

  /// No description provided for @metricRevenue7Days.
  ///
  /// In en, this message translates to:
  /// **'Taken in 7 days'**
  String get metricRevenue7Days;

  /// No description provided for @metricSuccessRate.
  ///
  /// In en, this message translates to:
  /// **'Paid, of payments in 30 days'**
  String get metricSuccessRate;

  /// No description provided for @metricEndingSoon.
  ///
  /// In en, this message translates to:
  /// **'Passes ending in 3 days'**
  String get metricEndingSoon;

  /// No description provided for @metricFreeDays.
  ///
  /// In en, this message translates to:
  /// **'Free days given in 30 days'**
  String get metricFreeDays;

  /// No description provided for @subscribersByPlan.
  ///
  /// In en, this message translates to:
  /// **'Subscribers by plan: {list}'**
  String subscribersByPlan(String list);

  /// No description provided for @revenueChartTitle.
  ///
  /// In en, this message translates to:
  /// **'Money taken each day, last 30 days'**
  String get revenueChartTitle;

  /// No description provided for @revenueChartEmpty.
  ///
  /// In en, this message translates to:
  /// **'No figures yet.'**
  String get revenueChartEmpty;

  /// No description provided for @revenueChartNone.
  ///
  /// In en, this message translates to:
  /// **'Nothing taken in 30 days'**
  String get revenueChartNone;

  /// No description provided for @revenueChartDay.
  ///
  /// In en, this message translates to:
  /// **'{day}: {amount}, {count, plural, =0{no payments} =1{1 payment} other{{count} payments}}'**
  String revenueChartDay(String day, String amount, int count);

  /// No description provided for @showAsTable.
  ///
  /// In en, this message translates to:
  /// **'Show as table'**
  String get showAsTable;

  /// No description provided for @showAsChart.
  ///
  /// In en, this message translates to:
  /// **'Show as chart'**
  String get showAsChart;

  /// No description provided for @paymentsCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{No payments} =1{1 payment} other{{count} payments}}'**
  String paymentsCount(int count);

  /// No description provided for @searchPayments.
  ///
  /// In en, this message translates to:
  /// **'Search payments'**
  String get searchPayments;

  /// No description provided for @searchPaymentsHelp.
  ///
  /// In en, this message translates to:
  /// **'Email, phone, account or payment ID, Pesapal tracking ID or confirmation code'**
  String get searchPaymentsHelp;

  /// No description provided for @paymentStateWaiting.
  ///
  /// In en, this message translates to:
  /// **'Waiting'**
  String get paymentStateWaiting;

  /// No description provided for @paymentStatePaid.
  ///
  /// In en, this message translates to:
  /// **'Paid'**
  String get paymentStatePaid;

  /// No description provided for @paymentStateExpired.
  ///
  /// In en, this message translates to:
  /// **'Expired'**
  String get paymentStateExpired;

  /// No description provided for @paymentPlanFilter.
  ///
  /// In en, this message translates to:
  /// **'Plan'**
  String get paymentPlanFilter;

  /// No description provided for @paymentDates.
  ///
  /// In en, this message translates to:
  /// **'Any date'**
  String get paymentDates;

  /// No description provided for @paymentDatesChosen.
  ///
  /// In en, this message translates to:
  /// **'{from} to {to}'**
  String paymentDatesChosen(String from, String to);

  /// No description provided for @clearDates.
  ///
  /// In en, this message translates to:
  /// **'Any date'**
  String get clearDates;

  /// No description provided for @exportCsv.
  ///
  /// In en, this message translates to:
  /// **'Export CSV'**
  String get exportCsv;

  /// No description provided for @paymentsExported.
  ///
  /// In en, this message translates to:
  /// **'Saved {name}'**
  String paymentsExported(String name);

  /// No description provided for @exportWebOnly.
  ///
  /// In en, this message translates to:
  /// **'Exporting works in the browser only.'**
  String get exportWebOnly;

  /// No description provided for @searchSubscribers.
  ///
  /// In en, this message translates to:
  /// **'Search by email, phone or account ID'**
  String get searchSubscribers;

  /// No description provided for @settingFreeDaysDevices.
  ///
  /// In en, this message translates to:
  /// **'Devices with free days'**
  String get settingFreeDaysDevices;

  /// No description provided for @settingFreeDaysDevicesHelp.
  ///
  /// In en, this message translates to:
  /// **'Free days are for watching only, never downloading. How many devices can watch on them, 1 to 3. Applies to free days given from now on.'**
  String get settingFreeDaysDevicesHelp;

  /// No description provided for @settingFreeDaysStreams.
  ///
  /// In en, this message translates to:
  /// **'Streams at once with free days'**
  String get settingFreeDaysStreams;

  /// No description provided for @settingFreeDaysStreamsHelp.
  ///
  /// In en, this message translates to:
  /// **'How many of those devices can watch at the same time, 1 to 3.'**
  String get settingFreeDaysStreamsHelp;

  /// No description provided for @freeDaysName.
  ///
  /// In en, this message translates to:
  /// **'Free days'**
  String get freeDaysName;

  /// No description provided for @watchOnlyFact.
  ///
  /// In en, this message translates to:
  /// **'Watch only: no downloads'**
  String get watchOnlyFact;

  /// No description provided for @watchOnlyMessage.
  ///
  /// In en, this message translates to:
  /// **'Free days are for watching only. Choose a plan to download.'**
  String get watchOnlyMessage;

  /// No description provided for @giftName.
  ///
  /// In en, this message translates to:
  /// **'Gift'**
  String get giftName;

  /// No description provided for @noticeGiftTitle.
  ///
  /// In en, this message translates to:
  /// **'A gift for you'**
  String get noticeGiftTitle;

  /// No description provided for @giftsTitle.
  ///
  /// In en, this message translates to:
  /// **'Gifts'**
  String get giftsTitle;

  /// No description provided for @giftsNone.
  ///
  /// In en, this message translates to:
  /// **'No gifts yet.'**
  String get giftsNone;

  /// No description provided for @giftsCouldNotLoad.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load your gifts'**
  String get giftsCouldNotLoad;

  /// No description provided for @giftLine.
  ///
  /// In en, this message translates to:
  /// **'{days, plural, =1{1 day} other{{days} days}} of {plan}'**
  String giftLine(int days, String plan);

  /// No description provided for @giftStateAvailable.
  ///
  /// In en, this message translates to:
  /// **'Ready to redeem'**
  String get giftStateAvailable;

  /// No description provided for @giftStateRedeemed.
  ///
  /// In en, this message translates to:
  /// **'Redeemed'**
  String get giftStateRedeemed;

  /// No description provided for @giftStateExpired.
  ///
  /// In en, this message translates to:
  /// **'Expired'**
  String get giftStateExpired;

  /// No description provided for @giftStateWithdrawn.
  ///
  /// In en, this message translates to:
  /// **'Withdrawn'**
  String get giftStateWithdrawn;

  /// No description provided for @giftRedeemBy.
  ///
  /// In en, this message translates to:
  /// **'Redeem by {date}'**
  String giftRedeemBy(String date);

  /// No description provided for @giftWatchOnly.
  ///
  /// In en, this message translates to:
  /// **'The days start when you redeem, after any plan you have now. For watching only, not downloading.'**
  String get giftWatchOnly;

  /// No description provided for @giftRedeem.
  ///
  /// In en, this message translates to:
  /// **'Redeem'**
  String get giftRedeem;

  /// No description provided for @giftCode.
  ///
  /// In en, this message translates to:
  /// **'Gift code'**
  String get giftCode;

  /// No description provided for @giftCodeHelp.
  ///
  /// In en, this message translates to:
  /// **'Got a gift code by email? Enter it here.'**
  String get giftCodeHelp;

  /// No description provided for @giftCodeNeeded.
  ///
  /// In en, this message translates to:
  /// **'Enter the code from your gift\'s email.'**
  String get giftCodeNeeded;

  /// No description provided for @giftCodeWrong.
  ///
  /// In en, this message translates to:
  /// **'That code isn\'t right, or isn\'t for this account. Check it, or redeem your gift above.'**
  String get giftCodeWrong;

  /// No description provided for @giftRedeemed.
  ///
  /// In en, this message translates to:
  /// **'Gift redeemed: watch from {start} until {end}.'**
  String giftRedeemed(String start, String end);

  /// No description provided for @giftUsed.
  ///
  /// In en, this message translates to:
  /// **'This gift has already been redeemed.'**
  String get giftUsed;

  /// No description provided for @giftExpired.
  ///
  /// In en, this message translates to:
  /// **'This gift\'s redeem-by date has passed.'**
  String get giftExpired;

  /// No description provided for @giftWithdrawn.
  ///
  /// In en, this message translates to:
  /// **'This gift was withdrawn.'**
  String get giftWithdrawn;

  /// No description provided for @notificationGiftReceived.
  ///
  /// In en, this message translates to:
  /// **'You\'ve been given a gift: {plan}. Redeem it in Plans & membership.'**
  String notificationGiftReceived(String plan);

  /// No description provided for @vouchersTitle.
  ///
  /// In en, this message translates to:
  /// **'Gift vouchers'**
  String get vouchersTitle;

  /// No description provided for @vouchersNone.
  ///
  /// In en, this message translates to:
  /// **'No vouchers.'**
  String get vouchersNone;

  /// No description provided for @voucherIntro.
  ///
  /// In en, this message translates to:
  /// **'Each account gets its own voucher, emailed with a code. The days start when they redeem it, after any plan they have, and are for watching only, on the device and stream limits in Settings.'**
  String get voucherIntro;

  /// No description provided for @voucherGiftTo.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Gift a voucher} other{Gift a voucher to {count} accounts}}'**
  String voucherGiftTo(int count);

  /// No description provided for @voucherGiftOne.
  ///
  /// In en, this message translates to:
  /// **'Gift a voucher'**
  String get voucherGiftOne;

  /// No description provided for @voucherRedeemWithin.
  ///
  /// In en, this message translates to:
  /// **'Days to redeem it in, 1 to 365'**
  String get voucherRedeemWithin;

  /// No description provided for @voucherNote.
  ///
  /// In en, this message translates to:
  /// **'Note for the email (optional)'**
  String get voucherNote;

  /// No description provided for @voucherNoteHelp.
  ///
  /// In en, this message translates to:
  /// **'Shown to the account holder, such as why it\'s given.'**
  String get voucherNoteHelp;

  /// No description provided for @voucherSend.
  ///
  /// In en, this message translates to:
  /// **'Make and email'**
  String get voucherSend;

  /// No description provided for @vouchersMade.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 voucher made. Its email is on its way.} other{{count} vouchers made. Their emails are on their way.}}'**
  String vouchersMade(int count);

  /// No description provided for @voucherMade.
  ///
  /// In en, this message translates to:
  /// **'Made {date}'**
  String voucherMade(String date);

  /// No description provided for @voucherRedeemedOn.
  ///
  /// In en, this message translates to:
  /// **'Redeemed {date}'**
  String voucherRedeemedOn(String date);

  /// No description provided for @voucherEmailSent.
  ///
  /// In en, this message translates to:
  /// **'Email sent'**
  String get voucherEmailSent;

  /// No description provided for @voucherEmailFailedShort.
  ///
  /// In en, this message translates to:
  /// **'Email failed, trying again'**
  String get voucherEmailFailedShort;

  /// No description provided for @voucherEmailWaiting.
  ///
  /// In en, this message translates to:
  /// **'Email waiting'**
  String get voucherEmailWaiting;

  /// No description provided for @voucherResend.
  ///
  /// In en, this message translates to:
  /// **'Resend email'**
  String get voucherResend;

  /// No description provided for @voucherResendTitle.
  ///
  /// In en, this message translates to:
  /// **'Resend this voucher\'s email?'**
  String get voucherResendTitle;

  /// No description provided for @voucherResendMessage.
  ///
  /// In en, this message translates to:
  /// **'It\'s sent with a new code. The code in any earlier email stops working.'**
  String get voucherResendMessage;

  /// No description provided for @voucherResent.
  ///
  /// In en, this message translates to:
  /// **'Email sent again, with a new code.'**
  String get voucherResent;

  /// No description provided for @voucherEmailFailed.
  ///
  /// In en, this message translates to:
  /// **'The email couldn\'t be sent. It will be tried again.'**
  String get voucherEmailFailed;

  /// No description provided for @voucherRevoke.
  ///
  /// In en, this message translates to:
  /// **'Withdraw'**
  String get voucherRevoke;

  /// No description provided for @voucherRevokeTitle.
  ///
  /// In en, this message translates to:
  /// **'Withdraw this voucher?'**
  String get voucherRevokeTitle;

  /// No description provided for @voucherRevokeMessage.
  ///
  /// In en, this message translates to:
  /// **'It can\'t be redeemed after this. This can\'t be undone.'**
  String get voucherRevokeMessage;

  /// No description provided for @voucherRevoked.
  ///
  /// In en, this message translates to:
  /// **'Voucher withdrawn.'**
  String get voucherRevoked;

  /// No description provided for @chooseForVoucher.
  ///
  /// In en, this message translates to:
  /// **'Choose for a gift voucher'**
  String get chooseForVoucher;

  /// No description provided for @clearChosen.
  ///
  /// In en, this message translates to:
  /// **'Clear choice'**
  String get clearChosen;

  /// No description provided for @passGift.
  ///
  /// In en, this message translates to:
  /// **'Gift voucher'**
  String get passGift;

  /// No description provided for @accountAccessGift.
  ///
  /// In en, this message translates to:
  /// **'Gift until {date}'**
  String accountAccessGift(String date);

  /// No description provided for @downloadAllowance.
  ///
  /// In en, this message translates to:
  /// **'{used} of {limit} downloads of this title used on your plan: one on each device.'**
  String downloadAllowance(int used, int limit);

  /// No description provided for @downloadUsedMessage.
  ///
  /// In en, this message translates to:
  /// **'You\'ve already downloaded this on this device with this plan. Renew or change plan to download it again.'**
  String get downloadUsedMessage;

  /// No description provided for @downloadsFullMessage.
  ///
  /// In en, this message translates to:
  /// **'This has been downloaded on every device your plan allows. Renew or change plan to download it again.'**
  String get downloadsFullMessage;

  /// No description provided for @renewOrChangePlan.
  ///
  /// In en, this message translates to:
  /// **'Renew or change plan'**
  String get renewOrChangePlan;

  /// No description provided for @adminDownloadsOf.
  ///
  /// In en, this message translates to:
  /// **'Downloads'**
  String get adminDownloadsOf;

  /// No description provided for @adminDownloadsHelp.
  ///
  /// In en, this message translates to:
  /// **'On a paid plan, each device downloads each title once, on as many devices as the plan allows. A new plan or renewal starts again. Reset one only for a support case, such as a lost file.'**
  String get adminDownloadsHelp;

  /// No description provided for @adminDownloadsNone.
  ///
  /// In en, this message translates to:
  /// **'No downloads on a paid plan.'**
  String get adminDownloadsNone;

  /// No description provided for @downloadStateDone.
  ///
  /// In en, this message translates to:
  /// **'Downloaded'**
  String get downloadStateDone;

  /// No description provided for @downloadStateRunning.
  ///
  /// In en, this message translates to:
  /// **'Downloading'**
  String get downloadStateRunning;

  /// No description provided for @downloadStateReset.
  ///
  /// In en, this message translates to:
  /// **'Reset by an admin'**
  String get downloadStateReset;

  /// No description provided for @downloadStateLapsed.
  ///
  /// In en, this message translates to:
  /// **'Not finished'**
  String get downloadStateLapsed;

  /// No description provided for @resetDownload.
  ///
  /// In en, this message translates to:
  /// **'Reset'**
  String get resetDownload;

  /// No description provided for @resetDownloadTitle.
  ///
  /// In en, this message translates to:
  /// **'Reset this download?'**
  String get resetDownloadTitle;

  /// No description provided for @resetDownloadMessage.
  ///
  /// In en, this message translates to:
  /// **'{device} can download {title} again on this plan.'**
  String resetDownloadMessage(String title, String device);

  /// No description provided for @downloadResetDone.
  ///
  /// In en, this message translates to:
  /// **'Download reset.'**
  String get downloadResetDone;

  /// No description provided for @findAccounts.
  ///
  /// In en, this message translates to:
  /// **'Find any account'**
  String get findAccounts;

  /// No description provided for @findAccountsIntro.
  ///
  /// In en, this message translates to:
  /// **'Every account, whether or not it has ever paid. Open one to give free days or see its devices.'**
  String get findAccountsIntro;

  /// No description provided for @searchAccounts.
  ///
  /// In en, this message translates to:
  /// **'Search by email, name or account ID'**
  String get searchAccounts;

  /// No description provided for @accountsNone.
  ///
  /// In en, this message translates to:
  /// **'No account matches.'**
  String get accountsNone;

  /// No description provided for @showMoreAccounts.
  ///
  /// In en, this message translates to:
  /// **'Show more'**
  String get showMoreAccounts;

  /// No description provided for @accountAccessPaid.
  ///
  /// In en, this message translates to:
  /// **'{plan} until {date}'**
  String accountAccessPaid(String plan, String date);

  /// No description provided for @accountAccessFree.
  ///
  /// In en, this message translates to:
  /// **'Free days until {date}'**
  String accountAccessFree(String date);

  /// No description provided for @accountAccessNone.
  ///
  /// In en, this message translates to:
  /// **'No plan'**
  String get accountAccessNone;

  /// No description provided for @accountResultLine.
  ///
  /// In en, this message translates to:
  /// **'{access} · {devices, plural, =1{1 device} other{{devices} devices}} · joined {date}'**
  String accountResultLine(String access, int devices, String date);

  /// No description provided for @accountJoined.
  ///
  /// In en, this message translates to:
  /// **'Joined {date}'**
  String accountJoined(String date);

  /// No description provided for @accountUnconfirmed.
  ///
  /// In en, this message translates to:
  /// **'Email not confirmed'**
  String get accountUnconfirmed;

  /// No description provided for @accountBanned.
  ///
  /// In en, this message translates to:
  /// **'Banned'**
  String get accountBanned;

  /// No description provided for @endingWithin3Days.
  ///
  /// In en, this message translates to:
  /// **'Ending within 3 days'**
  String get endingWithin3Days;

  /// No description provided for @paymentContact.
  ///
  /// In en, this message translates to:
  /// **'Contact'**
  String get paymentContact;

  /// No description provided for @paymentMethod.
  ///
  /// In en, this message translates to:
  /// **'Paid with'**
  String get paymentMethod;

  /// No description provided for @paymentConfirmationCode.
  ///
  /// In en, this message translates to:
  /// **'Confirmation code'**
  String get paymentConfirmationCode;

  /// No description provided for @paymentTrackingId.
  ///
  /// In en, this message translates to:
  /// **'Pesapal tracking ID'**
  String get paymentTrackingId;

  /// No description provided for @paymentId.
  ///
  /// In en, this message translates to:
  /// **'Payment ID'**
  String get paymentId;

  /// No description provided for @paymentReason.
  ///
  /// In en, this message translates to:
  /// **'Why'**
  String get paymentReason;

  /// No description provided for @paymentTimeline.
  ///
  /// In en, this message translates to:
  /// **'What happened'**
  String get paymentTimeline;

  /// No description provided for @paymentTimeNotRecorded.
  ///
  /// In en, this message translates to:
  /// **'time not recorded'**
  String get paymentTimeNotRecorded;

  /// No description provided for @stepStarted.
  ///
  /// In en, this message translates to:
  /// **'Started in the app'**
  String get stepStarted;

  /// No description provided for @stepSent.
  ///
  /// In en, this message translates to:
  /// **'Sent to Pesapal'**
  String get stepSent;

  /// No description provided for @stepCompleted.
  ///
  /// In en, this message translates to:
  /// **'Paid'**
  String get stepCompleted;

  /// No description provided for @stepFailed.
  ///
  /// In en, this message translates to:
  /// **'Failed'**
  String get stepFailed;

  /// No description provided for @stepExpired.
  ///
  /// In en, this message translates to:
  /// **'Expired, not paid'**
  String get stepExpired;

  /// No description provided for @stepReversed.
  ///
  /// In en, this message translates to:
  /// **'Reversed by Pesapal'**
  String get stepReversed;

  /// No description provided for @stepRefunded.
  ///
  /// In en, this message translates to:
  /// **'Marked refunded'**
  String get stepRefunded;

  /// No description provided for @paymentMadePass.
  ///
  /// In en, this message translates to:
  /// **'Its pass: {from} to {to}'**
  String paymentMadePass(String from, String to);

  /// No description provided for @paymentExpiredHelp.
  ///
  /// In en, this message translates to:
  /// **'Not paid in time. If the viewer says they paid, re-check with Pesapal: a payment that went through is completed, with its pass.'**
  String get paymentExpiredHelp;

  /// No description provided for @recheckWithPesapal.
  ///
  /// In en, this message translates to:
  /// **'Re-check with Pesapal'**
  String get recheckWithPesapal;

  /// No description provided for @paymentRechecked.
  ///
  /// In en, this message translates to:
  /// **'Pesapal checked: {state}'**
  String paymentRechecked(String state);

  /// No description provided for @refundHowTo.
  ///
  /// In en, this message translates to:
  /// **'Refunds are made on Pesapal\'s dashboard, which doesn\'t tell VeloraUG. Then mark it refunded here: its pass ends at once.'**
  String get refundHowTo;

  /// No description provided for @openAccount.
  ///
  /// In en, this message translates to:
  /// **'Open account'**
  String get openAccount;

  /// No description provided for @accountShort.
  ///
  /// In en, this message translates to:
  /// **'Account {id}'**
  String accountShort(String id);

  /// No description provided for @accountIdLine.
  ///
  /// In en, this message translates to:
  /// **'Account ID {id}'**
  String accountIdLine(String id);

  /// No description provided for @adminPasses.
  ///
  /// In en, this message translates to:
  /// **'Passes'**
  String get adminPasses;

  /// No description provided for @passesNone.
  ///
  /// In en, this message translates to:
  /// **'No passes.'**
  String get passesNone;

  /// No description provided for @passFromTo.
  ///
  /// In en, this message translates to:
  /// **'{from} to {to}'**
  String passFromTo(String from, String to);

  /// No description provided for @passBought.
  ///
  /// In en, this message translates to:
  /// **'Bought'**
  String get passBought;

  /// No description provided for @passGiven.
  ///
  /// In en, this message translates to:
  /// **'Free days'**
  String get passGiven;

  /// No description provided for @passRunning.
  ///
  /// In en, this message translates to:
  /// **'Running'**
  String get passRunning;

  /// No description provided for @passQueued.
  ///
  /// In en, this message translates to:
  /// **'Still to come'**
  String get passQueued;

  /// No description provided for @passOver.
  ///
  /// In en, this message translates to:
  /// **'Over'**
  String get passOver;

  /// No description provided for @passEndedEarly.
  ///
  /// In en, this message translates to:
  /// **'Ended early'**
  String get passEndedEarly;

  /// No description provided for @revokePass.
  ///
  /// In en, this message translates to:
  /// **'Revoke'**
  String get revokePass;

  /// No description provided for @revokePassTitle.
  ///
  /// In en, this message translates to:
  /// **'Revoke this pass?'**
  String get revokePassTitle;

  /// No description provided for @revokePaidMessage.
  ///
  /// In en, this message translates to:
  /// **'{plan} ends now and what it plays stops. Its downloads are reset and any pass after it starts now. The payment stays recorded: mark it refunded separately if the money goes back. This can\'t be undone.'**
  String revokePaidMessage(String plan);

  /// No description provided for @revokeGivenMessage.
  ///
  /// In en, this message translates to:
  /// **'{plan} ends now and what it plays stops. Any pass after it starts now. This can\'t be undone.'**
  String revokeGivenMessage(String plan);

  /// No description provided for @passRevokedDone.
  ///
  /// In en, this message translates to:
  /// **'Pass revoked.'**
  String get passRevokedDone;

  /// No description provided for @freeDaysRevoked.
  ///
  /// In en, this message translates to:
  /// **'Revoked'**
  String get freeDaysRevoked;

  /// No description provided for @freeDaysTitle.
  ///
  /// In en, this message translates to:
  /// **'Free days given'**
  String get freeDaysTitle;

  /// No description provided for @freeDaysNone.
  ///
  /// In en, this message translates to:
  /// **'None.'**
  String get freeDaysNone;

  /// No description provided for @freeDaysLine.
  ///
  /// In en, this message translates to:
  /// **'{days, plural, =1{1 day of {plan}} other{{days} days of {plan}}}'**
  String freeDaysLine(int days, String plan);

  /// No description provided for @givenBy.
  ///
  /// In en, this message translates to:
  /// **'by {email}'**
  String givenBy(String email);

  /// No description provided for @giveFreeDays.
  ///
  /// In en, this message translates to:
  /// **'Give free days'**
  String get giveFreeDays;

  /// No description provided for @giveFreeDaysIntro.
  ///
  /// In en, this message translates to:
  /// **'They start when this account\'s passes end, or now if it has none: so they extend a pass, or start one. They are never counted as money. Free days are for watching only, never downloading, on the device and stream limits in Settings; the plan only names them.'**
  String get giveFreeDaysIntro;

  /// No description provided for @freeDaysPlan.
  ///
  /// In en, this message translates to:
  /// **'Plan'**
  String get freeDaysPlan;

  /// No description provided for @freeDaysCount.
  ///
  /// In en, this message translates to:
  /// **'Days, 1 to 90'**
  String get freeDaysCount;

  /// No description provided for @freeDaysReason.
  ///
  /// In en, this message translates to:
  /// **'Why'**
  String get freeDaysReason;

  /// No description provided for @freeDaysReasonHelp.
  ///
  /// In en, this message translates to:
  /// **'Kept with the days, for other admins. Such as: sorry for Sunday\'s outage.'**
  String get freeDaysReasonHelp;

  /// No description provided for @freeDaysGiven.
  ///
  /// In en, this message translates to:
  /// **'Free days given: {from} to {to}'**
  String freeDaysGiven(String from, String to);

  /// No description provided for @adminSettingsIntro.
  ///
  /// In en, this message translates to:
  /// **'How VeloraUG runs. Changes to the first parts are saved together, with Save at the bottom.'**
  String get adminSettingsIntro;

  /// No description provided for @settingsSupport.
  ///
  /// In en, this message translates to:
  /// **'Support contacts'**
  String get settingsSupport;

  /// No description provided for @settingsMaintenance.
  ///
  /// In en, this message translates to:
  /// **'Maintenance'**
  String get settingsMaintenance;

  /// No description provided for @settingsPayments.
  ///
  /// In en, this message translates to:
  /// **'Payments'**
  String get settingsPayments;

  /// No description provided for @settingsViewers.
  ///
  /// In en, this message translates to:
  /// **'Viewers'**
  String get settingsViewers;

  /// No description provided for @settingsContent.
  ///
  /// In en, this message translates to:
  /// **'Content defaults'**
  String get settingsContent;

  /// No description provided for @settingsPlans.
  ///
  /// In en, this message translates to:
  /// **'Plans and pricing'**
  String get settingsPlans;

  /// No description provided for @settingsAbout.
  ///
  /// In en, this message translates to:
  /// **'About'**
  String get settingsAbout;

  /// No description provided for @settingsUnsaved.
  ///
  /// In en, this message translates to:
  /// **'Not saved'**
  String get settingsUnsaved;

  /// No description provided for @settingsUndo.
  ///
  /// In en, this message translates to:
  /// **'Undo changes'**
  String get settingsUndo;

  /// No description provided for @settingsUseDefaults.
  ///
  /// In en, this message translates to:
  /// **'Use defaults'**
  String get settingsUseDefaults;

  /// No description provided for @settingsSave.
  ///
  /// In en, this message translates to:
  /// **'Save'**
  String get settingsSave;

  /// No description provided for @settingsDiscard.
  ///
  /// In en, this message translates to:
  /// **'Discard'**
  String get settingsDiscard;

  /// No description provided for @settingsUnsavedParts.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{Changes in 1 part aren\'t saved} other{Changes in {count} parts aren\'t saved}}'**
  String settingsUnsavedParts(int count);

  /// No description provided for @settingsSaved.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 setting saved} other{{count} settings saved}}'**
  String settingsSaved(int count);

  /// No description provided for @settingsFixFirst.
  ///
  /// In en, this message translates to:
  /// **'Some settings need fixing first: see the red notes.'**
  String get settingsFixFirst;

  /// No description provided for @settingsSupportIntro.
  ///
  /// In en, this message translates to:
  /// **'Shown to viewers under Settings, Help and support. Leave one empty to leave it out.'**
  String get settingsSupportIntro;

  /// No description provided for @settingSupportEmail.
  ///
  /// In en, this message translates to:
  /// **'Support email'**
  String get settingSupportEmail;

  /// No description provided for @settingSupportPhone.
  ///
  /// In en, this message translates to:
  /// **'Support phone'**
  String get settingSupportPhone;

  /// No description provided for @settingSupportWhatsapp.
  ///
  /// In en, this message translates to:
  /// **'Support WhatsApp'**
  String get settingSupportWhatsapp;

  /// No description provided for @settingPhoneInvalid.
  ///
  /// In en, this message translates to:
  /// **'Give the whole number, starting +256'**
  String get settingPhoneInvalid;

  /// No description provided for @settingMaintenance.
  ///
  /// In en, this message translates to:
  /// **'Maintenance mode'**
  String get settingMaintenance;

  /// No description provided for @settingMaintenanceHelp.
  ///
  /// In en, this message translates to:
  /// **'Viewers see a notice at the top of the app, and can\'t buy passes. Watching and downloads carry on.'**
  String get settingMaintenanceHelp;

  /// No description provided for @settingMaintenanceMessage.
  ///
  /// In en, this message translates to:
  /// **'Message for viewers'**
  String get settingMaintenanceMessage;

  /// No description provided for @settingMaintenanceMessageHelp.
  ///
  /// In en, this message translates to:
  /// **'Such as: We\'re upgrading VeloraUG. Back by 6pm. Empty: a general notice.'**
  String get settingMaintenanceMessageHelp;

  /// No description provided for @settingMaintenancePreview.
  ///
  /// In en, this message translates to:
  /// **'What viewers will see'**
  String get settingMaintenancePreview;

  /// No description provided for @maintenanceTitle.
  ///
  /// In en, this message translates to:
  /// **'VeloraUG is being worked on'**
  String get maintenanceTitle;

  /// No description provided for @maintenanceDefault.
  ///
  /// In en, this message translates to:
  /// **'Some things may not work for a while, and passes can\'t be bought until it\'s done.'**
  String get maintenanceDefault;

  /// No description provided for @settingProvider.
  ///
  /// In en, this message translates to:
  /// **'Payment provider'**
  String get settingProvider;

  /// No description provided for @settingPesapalMode.
  ///
  /// In en, this message translates to:
  /// **'Pesapal, {mode}'**
  String settingPesapalMode(String mode);

  /// No description provided for @settingLive.
  ///
  /// In en, this message translates to:
  /// **'live'**
  String get settingLive;

  /// No description provided for @settingSandbox.
  ///
  /// In en, this message translates to:
  /// **'sandbox, for testing'**
  String get settingSandbox;

  /// No description provided for @settingNotSetUp.
  ///
  /// In en, this message translates to:
  /// **'Not set up'**
  String get settingNotSetUp;

  /// No description provided for @settingProviderHelp.
  ///
  /// In en, this message translates to:
  /// **'Pesapal\'s keys and mode are set on the server, where they stay secret.'**
  String get settingProviderHelp;

  /// No description provided for @settingTimeout.
  ///
  /// In en, this message translates to:
  /// **'Give up on unpaid payments after, in minutes'**
  String get settingTimeout;

  /// No description provided for @settingTimeoutHelp.
  ///
  /// In en, this message translates to:
  /// **'5 to 1,440. Empty: the server\'s {minutes}. Pesapal is asked first, and a payment paid later is still honoured.'**
  String settingTimeoutHelp(int minutes);

  /// No description provided for @settingReminderDays.
  ///
  /// In en, this message translates to:
  /// **'Remind viewers before their pass ends, in days'**
  String get settingReminderDays;

  /// No description provided for @settingReminderDaysHelp.
  ///
  /// In en, this message translates to:
  /// **'1 to 14. Viewers get a notification that many days before.'**
  String get settingReminderDaysHelp;

  /// No description provided for @settingDefaultLanguage.
  ///
  /// In en, this message translates to:
  /// **'Language of new drafts'**
  String get settingDefaultLanguage;

  /// No description provided for @settingDefaultLanguageHelp.
  ///
  /// In en, this message translates to:
  /// **'Chosen at first in New draft and for uploads. Add languages below.'**
  String get settingDefaultLanguageHelp;

  /// No description provided for @settingVideoLimit.
  ///
  /// In en, this message translates to:
  /// **'Largest video'**
  String get settingVideoLimit;

  /// No description provided for @settingVideoLimitValue.
  ///
  /// In en, this message translates to:
  /// **'{size} GB a file'**
  String settingVideoLimitValue(int size);

  /// No description provided for @settingImageLimit.
  ///
  /// In en, this message translates to:
  /// **'Largest poster or photo'**
  String get settingImageLimit;

  /// No description provided for @settingImageLimitValue.
  ///
  /// In en, this message translates to:
  /// **'{size} MB'**
  String settingImageLimitValue(int size);

  /// No description provided for @settingQualities.
  ///
  /// In en, this message translates to:
  /// **'Qualities made'**
  String get settingQualities;

  /// No description provided for @settingServerFixedHelp.
  ///
  /// In en, this message translates to:
  /// **'These are set by the upload server and the media worker. Each video gets the qualities its original can fill.'**
  String get settingServerFixedHelp;

  /// No description provided for @settingPlansHelp.
  ///
  /// In en, this message translates to:
  /// **'Plans, prices and which is featured are set under Subscriptions, beside their payments.'**
  String get settingPlansHelp;

  /// No description provided for @openSubscriptions.
  ///
  /// In en, this message translates to:
  /// **'Open Subscriptions'**
  String get openSubscriptions;

  /// No description provided for @adminRolesNote.
  ///
  /// In en, this message translates to:
  /// **'Every admin can do everything. Roles with fewer rights aren\'t set up yet.'**
  String get adminRolesNote;

  /// No description provided for @aboutEnvironment.
  ///
  /// In en, this message translates to:
  /// **'Server'**
  String get aboutEnvironment;

  /// No description provided for @aboutApiVersion.
  ///
  /// In en, this message translates to:
  /// **'API version'**
  String get aboutApiVersion;

  /// No description provided for @aboutSchemaVersion.
  ///
  /// In en, this message translates to:
  /// **'Database migration'**
  String get aboutSchemaVersion;

  /// No description provided for @aboutUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown'**
  String get aboutUnknown;

  /// No description provided for @aboutTmdb2.
  ///
  /// In en, this message translates to:
  /// **'TMDB details'**
  String get aboutTmdb2;

  /// No description provided for @aboutPlayback.
  ///
  /// In en, this message translates to:
  /// **'Playback'**
  String get aboutPlayback;

  /// No description provided for @aboutOn.
  ///
  /// In en, this message translates to:
  /// **'On'**
  String get aboutOn;

  /// No description provided for @aboutOff.
  ///
  /// In en, this message translates to:
  /// **'Not set up'**
  String get aboutOff;

  /// No description provided for @supportGroup.
  ///
  /// In en, this message translates to:
  /// **'Help and support'**
  String get supportGroup;

  /// No description provided for @supportWhatsapp.
  ///
  /// In en, this message translates to:
  /// **'Chat on WhatsApp'**
  String get supportWhatsapp;

  /// No description provided for @supportCall.
  ///
  /// In en, this message translates to:
  /// **'Call us'**
  String get supportCall;

  /// No description provided for @supportEmail.
  ///
  /// In en, this message translates to:
  /// **'Email us'**
  String get supportEmail;

  /// An age rating badge: the title suits everyone.
  ///
  /// In en, this message translates to:
  /// **'All ages'**
  String get ageRatingAll;

  /// An age rating badge, such as 16+.
  ///
  /// In en, this message translates to:
  /// **'{age}+'**
  String ageRatingAndOver(String age);

  /// No description provided for @ageRatingAllSemantics.
  ///
  /// In en, this message translates to:
  /// **'Suitable for all ages'**
  String get ageRatingAllSemantics;

  /// Read out for an age rating badge.
  ///
  /// In en, this message translates to:
  /// **'For ages {age} and over'**
  String ageRatingSemantics(String age);

  /// No description provided for @ageRatingField.
  ///
  /// In en, this message translates to:
  /// **'Age rating (optional)'**
  String get ageRatingField;

  /// No description provided for @ageRatingNotSet.
  ///
  /// In en, this message translates to:
  /// **'Not set'**
  String get ageRatingNotSet;

  /// No description provided for @ageRatingHelp.
  ///
  /// In en, this message translates to:
  /// **'Who the title suits. Set by you, not TMDB. Every VJ\'s version of this title shares it.'**
  String get ageRatingHelp;

  /// No description provided for @ageRatingNeedsDetails.
  ///
  /// In en, this message translates to:
  /// **'Choose or type the details first to set an age rating.'**
  String get ageRatingNeedsDetails;

  /// No description provided for @trailerOptional.
  ///
  /// In en, this message translates to:
  /// **'Trailer, a YouTube address (optional)'**
  String get trailerOptional;

  /// No description provided for @chooseBackdrop.
  ///
  /// In en, this message translates to:
  /// **'Choose a backdrop (optional)'**
  String get chooseBackdrop;

  /// No description provided for @backdropChosen.
  ///
  /// In en, this message translates to:
  /// **'Backdrop chosen. It is uploaded when you save.'**
  String get backdropChosen;

  /// No description provided for @detailsMissingFromTmdb.
  ///
  /// In en, this message translates to:
  /// **'Details missing from TMDB'**
  String get detailsMissingFromTmdb;

  /// No description provided for @reuseTitleDetails.
  ///
  /// In en, this message translates to:
  /// **'Use details from a published title'**
  String get reuseTitleDetails;

  /// No description provided for @reuseSearchHelpMovie.
  ///
  /// In en, this message translates to:
  /// **'Search published movies by title. Try it without its part number.'**
  String get reuseSearchHelpMovie;

  /// No description provided for @reuseSearchHelpSeries.
  ///
  /// In en, this message translates to:
  /// **'Search published series by title. Try it without its season number.'**
  String get reuseSearchHelpSeries;

  /// No description provided for @reuseNoResults.
  ///
  /// In en, this message translates to:
  /// **'No published titles match that.'**
  String get reuseNoResults;

  /// When a series' first episode was published, in the list of titles to reuse.
  ///
  /// In en, this message translates to:
  /// **'S{season} E{episode} published {date}'**
  String reuseFirstEpisode(int season, int episode, String date);

  /// No description provided for @reuseShared.
  ///
  /// In en, this message translates to:
  /// **'Its details, poster and backdrop are shared, not uploaded again. Also copy its own:'**
  String get reuseShared;

  /// No description provided for @reuseCopyDescription.
  ///
  /// In en, this message translates to:
  /// **'Description'**
  String get reuseCopyDescription;

  /// No description provided for @reuseItHasNone.
  ///
  /// In en, this message translates to:
  /// **'It has none'**
  String get reuseItHasNone;

  /// No description provided for @reuseReplace.
  ///
  /// In en, this message translates to:
  /// **'Replace what this title already has'**
  String get reuseReplace;

  /// No description provided for @reuseReplaceHelp.
  ///
  /// In en, this message translates to:
  /// **'Off: only what this title is missing is filled in.'**
  String get reuseReplaceHelp;

  /// No description provided for @reuseUse.
  ///
  /// In en, this message translates to:
  /// **'Use these details'**
  String get reuseUse;

  /// No description provided for @detailsSamePublished.
  ///
  /// In en, this message translates to:
  /// **'Same as a published title'**
  String get detailsSamePublished;

  /// No description provided for @detailsSamePublishedHelp.
  ///
  /// In en, this message translates to:
  /// **'Share a published title\'s details, poster and backdrop. Nothing is typed or uploaded again.'**
  String get detailsSamePublishedHelp;

  /// No description provided for @choosePublishedTitle.
  ///
  /// In en, this message translates to:
  /// **'Choose a published title'**
  String get choosePublishedTitle;

  /// No description provided for @changePublishedTitle.
  ///
  /// In en, this message translates to:
  /// **'Choose another'**
  String get changePublishedTitle;

  /// No description provided for @reuseChooseFirst.
  ///
  /// In en, this message translates to:
  /// **'Choose the published title to share details with, or pick another way.'**
  String get reuseChooseFirst;

  /// No description provided for @sharedDetailsNote.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 other title shares these details.} other{{count} other titles share these details.}}'**
  String sharedDetailsNote(int count);

  /// No description provided for @sharedDetailsTitle.
  ///
  /// In en, this message translates to:
  /// **'These details are shared'**
  String get sharedDetailsTitle;

  /// No description provided for @sharedDetailsMessage.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 other title uses these details.} other{{count} other titles use these details.}} Change the age rating for all of them, or give this title its own copy first? Its own copy no longer follows TMDB, nor shows TMDB\'s rating.'**
  String sharedDetailsMessage(int count);

  /// No description provided for @sharedChangeAll.
  ///
  /// In en, this message translates to:
  /// **'Change for all'**
  String get sharedChangeAll;

  /// No description provided for @sharedOwnCopy.
  ///
  /// In en, this message translates to:
  /// **'Own copy for this title'**
  String get sharedOwnCopy;

  /// An upload the server can't take yet, such as when its storage is nearly full. reason is the server's own sentence.
  ///
  /// In en, this message translates to:
  /// **'{reason} Trying again in {minutes} min.'**
  String uploadServerWaiting(String reason, int minutes);

  /// No description provided for @uploadServerWaitingNoReason.
  ///
  /// In en, this message translates to:
  /// **'The server can\'t take this upload yet. Trying again in {minutes} min.'**
  String uploadServerWaitingNoReason(int minutes);

  /// No description provided for @adminStorage.
  ///
  /// In en, this message translates to:
  /// **'Storage'**
  String get adminStorage;

  /// No description provided for @storageIntro.
  ///
  /// In en, this message translates to:
  /// **'The media disk, the conversion queue, alerts and cleanup, from the server\'s own reports. It refreshes every 15 seconds.'**
  String get storageIntro;

  /// No description provided for @storageUpdated.
  ///
  /// In en, this message translates to:
  /// **'Updated {time}'**
  String storageUpdated(String time);

  /// No description provided for @storageHealth.
  ///
  /// In en, this message translates to:
  /// **'Health'**
  String get storageHealth;

  /// No description provided for @storageWorkerOk.
  ///
  /// In en, this message translates to:
  /// **'Worker reporting'**
  String get storageWorkerOk;

  /// No description provided for @storageWorkerSilent.
  ///
  /// In en, this message translates to:
  /// **'Worker silent'**
  String get storageWorkerSilent;

  /// No description provided for @storageWorkerSilentFor.
  ///
  /// In en, this message translates to:
  /// **'The media worker last reported {minutes} min ago. Nothing converts or publishes while it\'s silent.'**
  String storageWorkerSilentFor(int minutes);

  /// No description provided for @storageNoReport.
  ///
  /// In en, this message translates to:
  /// **'The media worker hasn\'t reported yet.'**
  String get storageNoReport;

  /// No description provided for @storageUploadsOpen.
  ///
  /// In en, this message translates to:
  /// **'Uploads open'**
  String get storageUploadsOpen;

  /// No description provided for @storageUploadsPaused.
  ///
  /// In en, this message translates to:
  /// **'Uploads paused'**
  String get storageUploadsPaused;

  /// No description provided for @storagePausedBecause.
  ///
  /// In en, this message translates to:
  /// **'Paused: {reason}'**
  String storagePausedBecause(String reason);

  /// No description provided for @storagePause.
  ///
  /// In en, this message translates to:
  /// **'Pause uploads'**
  String get storagePause;

  /// No description provided for @storageResume.
  ///
  /// In en, this message translates to:
  /// **'Resume uploads'**
  String get storageResume;

  /// No description provided for @storagePauseTitle.
  ///
  /// In en, this message translates to:
  /// **'Pause new uploads?'**
  String get storagePauseTitle;

  /// No description provided for @storagePauseMessage.
  ///
  /// In en, this message translates to:
  /// **'Uploads already started carry on. New ones wait, and try again by themselves, until uploads are resumed. Say why, for other admins.'**
  String get storagePauseMessage;

  /// No description provided for @storagePauseReason.
  ///
  /// In en, this message translates to:
  /// **'Why uploads are paused'**
  String get storagePauseReason;

  /// No description provided for @storagePaused.
  ///
  /// In en, this message translates to:
  /// **'New uploads paused'**
  String get storagePaused;

  /// No description provided for @storageResumeTitle.
  ///
  /// In en, this message translates to:
  /// **'Resume uploads?'**
  String get storageResumeTitle;

  /// No description provided for @storageResumeMessage.
  ///
  /// In en, this message translates to:
  /// **'New uploads start again, as long as the server has room for them.'**
  String get storageResumeMessage;

  /// No description provided for @storageResumed.
  ///
  /// In en, this message translates to:
  /// **'Uploads resumed'**
  String get storageResumed;

  /// No description provided for @storageDisk.
  ///
  /// In en, this message translates to:
  /// **'Media disk'**
  String get storageDisk;

  /// No description provided for @storageUsedOf.
  ///
  /// In en, this message translates to:
  /// **'{used} of {total} used, {percent}%'**
  String storageUsedOf(String used, String total, String percent);

  /// No description provided for @storageFree.
  ///
  /// In en, this message translates to:
  /// **'{free} free'**
  String storageFree(String free);

  /// No description provided for @storageOwed.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{No uploads in progress} =1{1 upload in progress still has {bytes} to send} other{{count} uploads in progress still have {bytes} to send}}'**
  String storageOwed(int count, String bytes);

  /// No description provided for @storageStale.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 upload idle for over a day ({bytes} unsent)} other{{count} uploads idle for over a day ({bytes} unsent)}}'**
  String storageStale(int count, String bytes);

  /// No description provided for @storageTrend.
  ///
  /// In en, this message translates to:
  /// **'Last 7 days'**
  String get storageTrend;

  /// No description provided for @storageTrendSummary.
  ///
  /// In en, this message translates to:
  /// **'Disk use went from {from}% to {to}% over the last 7 days'**
  String storageTrendSummary(String from, String to);

  /// No description provided for @storageQueue.
  ///
  /// In en, this message translates to:
  /// **'Queue'**
  String get storageQueue;

  /// No description provided for @storageQueueEmpty.
  ///
  /// In en, this message translates to:
  /// **'Nothing is waiting or converting.'**
  String get storageQueueEmpty;

  /// No description provided for @storageOldestWaiting.
  ///
  /// In en, this message translates to:
  /// **'Oldest waiting to convert: {age}'**
  String storageOldestWaiting(String age);

  /// No description provided for @storageDeferred.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 waiting to try again} other{{count} waiting to try again}}'**
  String storageDeferred(int count);

  /// No description provided for @storageReady24h.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{None ready in the last 24 hours} =1{1 ready in the last 24 hours} other{{count} ready in the last 24 hours}}'**
  String storageReady24h(int count);

  /// No description provided for @storageFailures.
  ///
  /// In en, this message translates to:
  /// **'Why videos wait or failed'**
  String get storageFailures;

  /// No description provided for @storageHours.
  ///
  /// In en, this message translates to:
  /// **'{hours} h'**
  String storageHours(int hours);

  /// No description provided for @storageMinutes.
  ///
  /// In en, this message translates to:
  /// **'{minutes} min'**
  String storageMinutes(int minutes);

  /// No description provided for @storageAlerts.
  ///
  /// In en, this message translates to:
  /// **'Alerts'**
  String get storageAlerts;

  /// No description provided for @storageNoAlerts.
  ///
  /// In en, this message translates to:
  /// **'No alerts. Storage and conversions look healthy.'**
  String get storageNoAlerts;

  /// No description provided for @storageCritical.
  ///
  /// In en, this message translates to:
  /// **'Critical'**
  String get storageCritical;

  /// No description provided for @storageWarning.
  ///
  /// In en, this message translates to:
  /// **'Warning'**
  String get storageWarning;

  /// No description provided for @storageSince.
  ///
  /// In en, this message translates to:
  /// **'Since {time}'**
  String storageSince(String time);

  /// No description provided for @storageVideos.
  ///
  /// In en, this message translates to:
  /// **'Videos'**
  String get storageVideos;

  /// No description provided for @storageFilterUnfinished.
  ///
  /// In en, this message translates to:
  /// **'Not finished'**
  String get storageFilterUnfinished;

  /// No description provided for @storageNoVideos.
  ///
  /// In en, this message translates to:
  /// **'No videos here.'**
  String get storageNoVideos;

  /// No description provided for @storageShowMore.
  ///
  /// In en, this message translates to:
  /// **'Show more ({count} left)'**
  String storageShowMore(int count);

  /// No description provided for @storageEpisodeTitle.
  ///
  /// In en, this message translates to:
  /// **'{title}, S{season} E{episode}'**
  String storageEpisodeTitle(String title, int season, int episode);

  /// No description provided for @storageQueuePlace.
  ///
  /// In en, this message translates to:
  /// **'Number {place} in the queue'**
  String storageQueuePlace(int place);

  /// No description provided for @storageAttempts.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 failed attempt} other{{count} failed attempts}}'**
  String storageAttempts(int count);

  /// No description provided for @storageTriesAgain.
  ///
  /// In en, this message translates to:
  /// **'Tries again at {time}'**
  String storageTriesAgain(String time);

  /// No description provided for @storageProgress.
  ///
  /// In en, this message translates to:
  /// **'{percent}% done'**
  String storageProgress(int percent);

  /// No description provided for @storageRetry.
  ///
  /// In en, this message translates to:
  /// **'Retry'**
  String get storageRetry;

  /// No description provided for @storageRetryTitle.
  ///
  /// In en, this message translates to:
  /// **'Convert this video again?'**
  String get storageRetryTitle;

  /// No description provided for @storageRetryMessage.
  ///
  /// In en, this message translates to:
  /// **'{title} goes back in the queue and is converted again from its upload.'**
  String storageRetryMessage(String title);

  /// No description provided for @storageRetried.
  ///
  /// In en, this message translates to:
  /// **'Back in the queue'**
  String get storageRetried;

  /// No description provided for @storageDiscard.
  ///
  /// In en, this message translates to:
  /// **'Discard'**
  String get storageDiscard;

  /// No description provided for @storageDiscardTitle.
  ///
  /// In en, this message translates to:
  /// **'Discard this video?'**
  String get storageDiscardTitle;

  /// No description provided for @storageDiscardMessage.
  ///
  /// In en, this message translates to:
  /// **'The upload of {title} is deleted from the server. Its draft stays, ready for a new upload. This can\'t be undone.'**
  String storageDiscardMessage(String title);

  /// No description provided for @storageDiscarded.
  ///
  /// In en, this message translates to:
  /// **'Discarded. The server deletes its upload shortly.'**
  String get storageDiscarded;

  /// No description provided for @storageStateUploading.
  ///
  /// In en, this message translates to:
  /// **'Uploading'**
  String get storageStateUploading;

  /// No description provided for @storageStateWaiting.
  ///
  /// In en, this message translates to:
  /// **'Waiting'**
  String get storageStateWaiting;

  /// No description provided for @storageStateChecking.
  ///
  /// In en, this message translates to:
  /// **'Checking'**
  String get storageStateChecking;

  /// No description provided for @storageStateConverting.
  ///
  /// In en, this message translates to:
  /// **'Converting'**
  String get storageStateConverting;

  /// No description provided for @storageStatePublishing.
  ///
  /// In en, this message translates to:
  /// **'Publishing'**
  String get storageStatePublishing;

  /// No description provided for @storageStateRemoving.
  ///
  /// In en, this message translates to:
  /// **'Removing'**
  String get storageStateRemoving;

  /// No description provided for @storageStateFailed.
  ///
  /// In en, this message translates to:
  /// **'Failed'**
  String get storageStateFailed;

  /// No description provided for @storageStateReady.
  ///
  /// In en, this message translates to:
  /// **'Ready'**
  String get storageStateReady;

  /// No description provided for @storageStateRefused.
  ///
  /// In en, this message translates to:
  /// **'Refused'**
  String get storageStateRefused;

  /// No description provided for @storageStateRemoved.
  ///
  /// In en, this message translates to:
  /// **'Removed'**
  String get storageStateRemoved;

  /// No description provided for @failureStorage.
  ///
  /// In en, this message translates to:
  /// **'Waiting for disk space'**
  String get failureStorage;

  /// No description provided for @failureOutputLimit.
  ///
  /// In en, this message translates to:
  /// **'The conversion grew too large'**
  String get failureOutputLimit;

  /// No description provided for @failureTimeout.
  ///
  /// In en, this message translates to:
  /// **'Took too long'**
  String get failureTimeout;

  /// No description provided for @failureConversion.
  ///
  /// In en, this message translates to:
  /// **'The video couldn\'t be converted'**
  String get failureConversion;

  /// No description provided for @failureConverter.
  ///
  /// In en, this message translates to:
  /// **'The converter wasn\'t answering'**
  String get failureConverter;

  /// No description provided for @failureWorker.
  ///
  /// In en, this message translates to:
  /// **'An error on the server'**
  String get failureWorker;

  /// No description provided for @failureMissing.
  ///
  /// In en, this message translates to:
  /// **'The upload is missing'**
  String get failureMissing;

  /// No description provided for @failurePublish.
  ///
  /// In en, this message translates to:
  /// **'Publishing to storage failed'**
  String get failurePublish;

  /// No description provided for @failureRemove.
  ///
  /// In en, this message translates to:
  /// **'Removing it failed'**
  String get failureRemove;

  /// No description provided for @storageCleanup.
  ///
  /// In en, this message translates to:
  /// **'Cleanup'**
  String get storageCleanup;

  /// No description provided for @storageCleanupIntro.
  ///
  /// In en, this message translates to:
  /// **'What the server could delete, from its check at {time}. Only what the database says is safe can be chosen here. The rest is for the server\'s runbook.'**
  String storageCleanupIntro(String time);

  /// No description provided for @storageCleanupNoPreview.
  ///
  /// In en, this message translates to:
  /// **'The server hasn\'t checked its files yet.'**
  String get storageCleanupNoPreview;

  /// No description provided for @storageEntries.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 item, {bytes}} other{{count} items, {bytes}}}'**
  String storageEntries(int count, String bytes);

  /// No description provided for @storageNeedsReview.
  ///
  /// In en, this message translates to:
  /// **'for review on the server'**
  String get storageNeedsReview;

  /// No description provided for @storageKept.
  ///
  /// In en, this message translates to:
  /// **'kept'**
  String get storageKept;

  /// No description provided for @storageCleanupAction.
  ///
  /// In en, this message translates to:
  /// **'Delete selected'**
  String get storageCleanupAction;

  /// No description provided for @storageCleanupTitle.
  ///
  /// In en, this message translates to:
  /// **'Delete these files from the server?'**
  String get storageCleanupTitle;

  /// No description provided for @storageCleanupMessage.
  ///
  /// In en, this message translates to:
  /// **'About {bytes} is deleted by the media worker, after it checks each file again. It runs only if cleanup is enabled on the server. This can\'t be undone.'**
  String storageCleanupMessage(String bytes);

  /// No description provided for @storageCleanupRequested.
  ///
  /// In en, this message translates to:
  /// **'Cleanup asked for. The server does it within a minute.'**
  String get storageCleanupRequested;

  /// No description provided for @storageCleanupWaiting.
  ///
  /// In en, this message translates to:
  /// **'A cleanup is waiting or running.'**
  String get storageCleanupWaiting;

  /// No description provided for @storageRecentCleanups.
  ///
  /// In en, this message translates to:
  /// **'Recent cleanups'**
  String get storageRecentCleanups;

  /// No description provided for @storageFreed.
  ///
  /// In en, this message translates to:
  /// **'{bytes} freed'**
  String storageFreed(String bytes);

  /// No description provided for @requestPending.
  ///
  /// In en, this message translates to:
  /// **'Waiting'**
  String get requestPending;

  /// No description provided for @requestRunning.
  ///
  /// In en, this message translates to:
  /// **'Running'**
  String get requestRunning;

  /// No description provided for @requestDone.
  ///
  /// In en, this message translates to:
  /// **'Done'**
  String get requestDone;

  /// No description provided for @requestRefused.
  ///
  /// In en, this message translates to:
  /// **'Refused'**
  String get requestRefused;

  /// No description provided for @requestFailed.
  ///
  /// In en, this message translates to:
  /// **'Failed'**
  String get requestFailed;

  /// No description provided for @cleanupPublished.
  ///
  /// In en, this message translates to:
  /// **'Copies of published videos'**
  String get cleanupPublished;

  /// No description provided for @cleanupRemoved.
  ///
  /// In en, this message translates to:
  /// **'Copies of deleted videos'**
  String get cleanupRemoved;

  /// No description provided for @cleanupRefused.
  ///
  /// In en, this message translates to:
  /// **'Refused uploads'**
  String get cleanupRefused;

  /// No description provided for @cleanupWorkspace.
  ///
  /// In en, this message translates to:
  /// **'Leftover conversion work'**
  String get cleanupWorkspace;

  /// No description provided for @cleanupExpired.
  ///
  /// In en, this message translates to:
  /// **'Uploads past their resume window'**
  String get cleanupExpired;

  /// No description provided for @cleanupQuarantineExpired.
  ///
  /// In en, this message translates to:
  /// **'Quarantined over 72 hours'**
  String get cleanupQuarantineExpired;

  /// No description provided for @cleanupOrphan.
  ///
  /// In en, this message translates to:
  /// **'Files with no record'**
  String get cleanupOrphan;

  /// No description provided for @cleanupUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown files'**
  String get cleanupUnknown;

  /// No description provided for @cleanupAbandoned.
  ///
  /// In en, this message translates to:
  /// **'Uploads idle for over a day'**
  String get cleanupAbandoned;

  /// No description provided for @cleanupFailedKept.
  ///
  /// In en, this message translates to:
  /// **'Failed videos kept over a week'**
  String get cleanupFailedKept;

  /// No description provided for @cleanupQuarantined.
  ///
  /// In en, this message translates to:
  /// **'In quarantine'**
  String get cleanupQuarantined;

  /// No description provided for @cleanupActive.
  ///
  /// In en, this message translates to:
  /// **'Uploads in progress'**
  String get cleanupActive;

  /// No description provided for @cleanupFailedSource.
  ///
  /// In en, this message translates to:
  /// **'Failed videos\' uploads'**
  String get cleanupFailedSource;

  /// No description provided for @cleanupInUse.
  ///
  /// In en, this message translates to:
  /// **'In use'**
  String get cleanupInUse;

  /// No description provided for @cleanupLink.
  ///
  /// In en, this message translates to:
  /// **'Links (never touched)'**
  String get cleanupLink;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['en'].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'en':
      return AppLocalizationsEn();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
